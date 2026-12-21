from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from routers import basic_dehaze as dehaze

ROOT = Path(__file__).resolve().parents[2]
HAZY_ROCKET = ROOT / "tests" / "fixtures" / "hazy-rocket.png"


def _legacy_dehaze_reference(img_bgr: np.ndarray, strength: float) -> np.ndarray:
    """旧版逐通道暗通道反解，仅用于回归对比色块被放大的程度。"""

    h, w = img_bgr.shape[:2]
    scale = min(1.0, 1600.0 / max(h, w))
    work_bgr = (
        cv2.resize(img_bgr, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else img_bgr
    )
    work = work_bgr.astype(np.float32) / 255.0
    dark = dehaze._dark_channel(work_bgr, 15)
    atmospheric = dehaze._estimate_atmospheric_light(work_bgr, dark)
    transmission = 1.0 - 0.95 * dehaze._dark_channel(work / atmospheric, 15)
    gray = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    transmission = dehaze._guided_filter(gray, transmission, max(8, min(60, min(work.shape[:2]) // 8)), 1e-3)
    transmission = np.clip(transmission, 0.1, 1.0)
    full = img_bgr.astype(np.float32) / 255.0
    recovered = (full - atmospheric) / transmission[..., None] + atmospheric
    return (np.clip(strength * recovered + (1.0 - strength) * full, 0, 1) * 255.0 + 0.5).astype(np.uint8)


def _sky_chroma_noise(image: np.ndarray) -> tuple[float, float, float, float]:
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    # 影像上方两座塔之间的大块缓变天空，不含火箭与桁架结构。
    sky = lab[20:220, 250:950]
    high_frequency = sky - cv2.GaussianBlur(sky, (0, 0), sigmaX=2.0, sigmaY=2.0)
    chroma_magnitude = float(np.sqrt((sky[..., 1] - 128.0) ** 2 + (sky[..., 2] - 128.0) ** 2).mean())
    return float(high_frequency[..., 0].std()), float(high_frequency[..., 1].std()), float(high_frequency[..., 2].std()), chroma_magnitude


def test_improved_dehaze_suppresses_color_blocks_and_excess_blue_cast():
    hazy = cv2.imread(str(HAZY_ROCKET))
    assert hazy is not None and hazy.shape[:2] == (810, 1200)
    improved = dehaze.dehaze_dark_channel(hazy, 0.9)
    legacy = _legacy_dehaze_reference(hazy, 0.9)
    assert improved.dtype == np.uint8 and improved.shape == hazy.shape
    assert np.array_equal(improved, dehaze.dehaze_dark_channel(hazy, 0.9))
    assert np.array_equal(improved, dehaze.compose_enhancements(hazy, 0.9))

    improved_l, improved_a, improved_b, improved_chroma = _sky_chroma_noise(improved)
    legacy_l, legacy_a, legacy_b, legacy_chroma = _sky_chroma_noise(legacy)
    # 旧版把输入中低幅度量化阶梯放大为明显亮度和彩色块。
    assert improved_l < legacy_l * 0.80
    assert improved_a < legacy_a * 0.80
    assert improved_b < legacy_b * 0.80
    # 三通道独立除法造成的过饱和偏色减弱。
    assert improved_chroma < legacy_chroma * 0.92
    assert float((improved[..., 0].mean() - improved[..., 2].mean())) < float((legacy[..., 0].mean() - legacy[..., 2].mean()))

    # 不能靠把整张图糊掉来消除色块：主要边缘梯度仍应保留并因去雾而增强。
    input_gray = cv2.cvtColor(hazy, cv2.COLOR_BGR2GRAY).astype(np.float32)
    output_gray = cv2.cvtColor(improved, cv2.COLOR_BGR2GRAY).astype(np.float32)
    input_edge = float(np.percentile(np.abs(cv2.Laplacian(input_gray, cv2.CV_32F)), 99))
    output_edge = float(np.percentile(np.abs(cv2.Laplacian(output_gray, cv2.CV_32F)), 99))
    assert output_edge > input_edge * 1.15
    clipped = float(np.mean((improved == 0) | (improved == 255)))
    assert clipped < 0.01


def test_dehaze_zero_strength_is_exact_identity_and_png_endpoint_is_lossless(client):
    hazy = cv2.imread(str(HAZY_ROCKET))
    assert np.array_equal(dehaze.dehaze_dark_channel(hazy, 0), hazy)
    ok, encoded = cv2.imencode(".png", hazy)
    assert ok
    response = client.post(
        "/api/enhance",
        files={"file": ("hazy.png", encoded.tobytes(), "image/png")},
        data={"dehaze_strength": "0.9", "equalize": "0", "smooth_level": "0", "sharpen_amount": "0"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    decoded = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
    # 组合接口输出无损 PNG：解码后与改进算法结果逐像素一致，不再被 JPEG 二次压缩破坏。
    assert np.array_equal(decoded, dehaze.dehaze_dark_channel(hazy, 0.9))
