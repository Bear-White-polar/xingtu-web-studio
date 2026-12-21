from __future__ import annotations

import hashlib

import cv2
import numpy as np
import pytest

from routers.basic_dehaze import (
    compose_enhancements,
    dehaze_dark_channel,
    equalize_histogram,
    sharpen_unsharp_mask,
    smooth_bilateral,
)


def post_effect(client, portrait_bytes, path: str, **fields):
    return client.post(
        path,
        files={"file": ("portrait.png", portrait_bytes, "image/png")},
        data={key: str(value) for key, value in fields.items()},
    )


@pytest.mark.parametrize(
    "path,field,values",
    [
        ("/api/dehaze", "strength", [0.1, 0.5, 0.9]),
        ("/api/sharpen", "amount", [0.1, 2.0, 12.0]),
        ("/api/smooth", "level", [1, 3, 5]),
    ],
)
def test_enhancement_endpoints_really_change_output_with_strength(client, portrait_bytes, path, field, values):
    responses = [post_effect(client, portrait_bytes, path, **{field: value}) for value in values]
    assert all(response.status_code == 200 for response in responses)
    digests = [hashlib.sha256(response.content).hexdigest() for response in responses]
    assert len(set(digests)) == len(values), f"{path} 的不同 {field} 返回了相同图片"
    arrays = [cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR) for response in responses]
    # 三个强度不能只是编码细节不同：解码后的像素也必须明显不同。
    assert np.mean(np.abs(arrays[0].astype(float) - arrays[-1].astype(float))) > 0.3


def test_dehaze_strength_progressively_recovers_more(portrait_bgr):
    # 人为合成一张带均匀雾气的图，恢复目标就是去雾前的清晰原图。
    atmosphere = np.array([220, 225, 230], np.float32)
    hazy = np.clip(portrait_bgr.astype(np.float32) * 0.58 + atmosphere * 0.42, 0, 255).astype(np.uint8)
    distances = []
    for strength in (0.0, 0.3, 0.6, 1.0):
        recovered = dehaze_dark_channel(hazy, strength)
        distances.append(float(np.abs(recovered.astype(np.float32) - portrait_bgr.astype(np.float32)).mean()))
    assert distances[0] > distances[1] > distances[2] > distances[3]


def test_sharpen_amount_progressively_raises_high_frequency_energy(portrait_bgr):
    gray = cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    base_laplacian = float(np.abs(cv2.Laplacian(gray, cv2.CV_32F)).mean())
    energies = [base_laplacian]
    for amount in (0.5, 2.0, 5.0):
        output = sharpen_unsharp_mask(portrait_bgr, amount)
        output_gray = cv2.cvtColor(output, cv2.COLOR_BGR2GRAY).astype(np.float32)
        energies.append(float(np.abs(cv2.Laplacian(output_gray, cv2.CV_32F)).mean()))
    assert energies[0] < energies[1] < energies[2] < energies[3]
    assert np.array_equal(sharpen_unsharp_mask(portrait_bgr, 0), portrait_bgr)


def test_smooth_level_progressively_reduces_texture(portrait_bgr):
    gray = cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    standard_deviations = [float((gray - cv2.GaussianBlur(gray, (0, 0), 1.2)).std())]
    for level in (1, 2, 3, 4, 5):
        output = smooth_bilateral(portrait_bgr, level)
        output_gray = cv2.cvtColor(output, cv2.COLOR_BGR2GRAY).astype(np.float32)
        standard_deviations.append(float((output_gray - cv2.GaussianBlur(output_gray, (0, 0), 1.2)).std()))
    # 从原图 → 1 → 2 → … → 5，高频纹理标准差逐步降低。
    assert all(later < earlier for earlier, later in zip(standard_deviations, standard_deviations[1:]))


def test_composed_enhancement_keeps_each_effect_once_in_fixed_order(portrait_bgr):
    # 组合函数应与按“去雾 → 均衡化 → 平滑 → 锐化”手工串行完全一致，每一项只贡献一次。
    manual = sharpen_unsharp_mask(
        smooth_bilateral(equalize_histogram(dehaze_dark_channel(portrait_bgr, 0.7)), 2), 1.5
    )
    composed = compose_enhancements(portrait_bgr, 0.7, 2, 1.5, True)
    assert np.array_equal(composed, manual)
    assert np.array_equal(compose_enhancements(portrait_bgr), portrait_bgr)
    dehaze_only = compose_enhancements(portrait_bgr, 0.7, 0, 0)
    sharp_only = compose_enhancements(portrait_bgr, 0, 0, 1.5)
    assert not np.array_equal(composed, dehaze_only)
    assert not np.array_equal(composed, sharp_only)
    assert not np.array_equal(composed, portrait_bgr)


def test_compose_endpoint_supports_incremental_stacking_without_reapplying(client, portrait_bytes):
    def post(**fields):
        return client.post(
            "/api/enhance",
            files={"file": ("portrait.png", portrait_bytes, "image/png")},
            data={key: str(value) for key, value in fields.items()},
        )

    dehaze = post(dehaze_strength=0.65)
    sharp = post(sharpen_amount=1.8)
    combined = post(dehaze_strength=0.65, sharpen_amount=1.8)
    smooth = post(smooth_level=3)
    triple = post(dehaze_strength=0.65, smooth_level=3, sharpen_amount=1.8)
    equalized = post(equalize=1)
    stacked_equalize = post(dehaze_strength=0.65, equalize=1, sharpen_amount=1.8)
    responses = (dehaze, sharp, combined, smooth, triple, equalized, stacked_equalize)
    assert all(response.status_code == 200 for response in responses)
    digests = [hashlib.sha256(response.content).hexdigest() for response in responses]
    assert len(set(digests)) == len(responses)
    assert all(response.headers["content-type"] == "image/png" for response in responses)

    # 同一个组合重复提交结果完全一致，不会因为再次点击而叠加一层。
    repeated = post(dehaze_strength=0.65, sharpen_amount=1.8)
    assert repeated.content == combined.content
    repeated_equalize = post(dehaze_strength=0.65, equalize=1, sharpen_amount=1.8)
    assert repeated_equalize.content == stacked_equalize.content
