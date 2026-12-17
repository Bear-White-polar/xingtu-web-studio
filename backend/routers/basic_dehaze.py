"""B 同学负责的基础图像增强与去雾接口。

接口列表：
- POST /api/dehaze    暗通道先验去雾（Dark Channel Prior）
- POST /api/equalize  直方图均衡化
- POST /api/sharpen   锐化
- POST /api/smooth    平滑

四个接口共用 ``_read_and_decode`` / ``_encode_jpeg``，统一处理上传校验与
JPEG 编解码；核心算法直接复用 OpenCV、NumPy 的成熟实现。

算法参考：
- He K., Sun J., Tang X. Single Image Haze Removal Using Dark Channel Prior.
  CVPR 2009 / IEEE TPAMI 2011.
- He K., Sun J., Tang X. Guided Image Filtering. IEEE TPAMI 2013.
"""

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

router = APIRouter()

JPEG_QUALITY = 95
# 去雾时先在不超过该尺寸的图上估计透射率，再回原图恢复，兼顾速度与细节
_DEHAZE_WORK_MAX_SIDE = 1600
_JPEG_RESPONSES = {
    200: {
        "content": {"image/jpeg": {}},
        "description": "处理后的 JPEG 图片二进制流",
    },
    400: {"description": "图片无法解析"},
}


async def _read_and_decode(file: UploadFile) -> np.ndarray:
    """读取上传文件并解码为 BGR 三通道图像；非法图片统一返回 400。"""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="上传的文件为空")
    img = cv2.imdecode(np.frombuffer(raw_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(
            status_code=400, detail="无法解析上传的图片文件，请确认格式为 JPEG/PNG"
        )
    return img


def _encode_jpeg(img: np.ndarray) -> bytes:
    """把 BGR 图像编码为 JPEG（质量 95），与 C 同学模块保持一致。"""
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
    if not ok:
        raise HTTPException(status_code=500, detail="图片编码失败")
    return buf.tobytes()


def _jpeg_response(img: np.ndarray) -> Response:
    """统一返回 image/jpeg 响应。"""
    return Response(content=_encode_jpeg(img), media_type="image/jpeg")


def _dark_channel(image: np.ndarray, patch_size: int = 15) -> np.ndarray:
    """计算暗通道：先取三通道最小值，再做最小值滤波（腐蚀）。"""
    min_channel = np.min(image, axis=2).astype(np.float32)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (patch_size, patch_size))
    return cv2.erode(min_channel, kernel, borderType=cv2.BORDER_REFLECT_101)


def _estimate_atmospheric_light(work_bgr: np.ndarray, dark: np.ndarray) -> np.ndarray:
    """取暗通道最亮的 0.1% 像素估计大气光 A，返回 0~1 的三通道向量。"""
    h, w = dark.shape
    num_pixels = max(1, int(h * w * 0.001))
    indices = np.argpartition(dark.ravel(), -num_pixels)[-num_pixels:]
    pixels = work_bgr.reshape(-1, 3)[indices].astype(np.float32) / 255.0
    # 候选区均值比单点最大值更稳健；限制下界，避免 A 过小导致透射率估计失真
    return np.clip(pixels.mean(axis=0), 0.1, 1.0)


def _guided_filter(guide: np.ndarray, src: np.ndarray, radius: int, eps: float) -> np.ndarray:
    """引导滤波（He et al., 2013）的 NumPy/OpenCV 实现，用于细化透射率图。"""
    ksize = (2 * radius + 1, 2 * radius + 1)
    guide = guide.astype(np.float32)
    src = src.astype(np.float32)

    mean_i = cv2.boxFilter(guide, cv2.CV_32F, ksize, borderType=cv2.BORDER_REFLECT_101)
    mean_p = cv2.boxFilter(src, cv2.CV_32F, ksize, borderType=cv2.BORDER_REFLECT_101)
    mean_ip = cv2.boxFilter(
        guide * src, cv2.CV_32F, ksize, borderType=cv2.BORDER_REFLECT_101
    )
    cov_ip = mean_ip - mean_i * mean_p

    mean_ii = cv2.boxFilter(
        guide * guide, cv2.CV_32F, ksize, borderType=cv2.BORDER_REFLECT_101
    )
    var_i = mean_ii - mean_i * mean_i
    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i

    mean_a = cv2.boxFilter(a, cv2.CV_32F, ksize, borderType=cv2.BORDER_REFLECT_101)
    mean_b = cv2.boxFilter(b, cv2.CV_32F, ksize, borderType=cv2.BORDER_REFLECT_101)
    return mean_a * guide + mean_b


def dehaze_dark_channel(img_bgr: np.ndarray, strength: float = 0.75) -> np.ndarray:
    """暗通道先验去雾（He et al., 2009）。

    大气散射模型：``I = J * t + A * (1 - t)``。
    1. 由暗通道最亮 0.1% 像素估计大气光 A；
    2. 估计透射率 ``t = 1 - omega * dark_channel(I / A)``，omega 取 0.95，
       并用引导滤波细化，避免块状伪影；
    3. 反解 ``J = (I - A) / max(t, t0) + A``，t0 取 0.1 防止除零放大噪声；
    4. ``strength`` 为去雾结果与原图的融合比例：0 返回原图，1 返回完整结果。
    """
    if strength <= 0.0:
        return img_bgr.copy()

    h, w = img_bgr.shape[:2]
    # 大图先缩小估计 A/t，恢复阶段仍在原分辨率计算，避免细节损失
    scale = min(1.0, _DEHAZE_WORK_MAX_SIDE / max(h, w))
    if scale < 1.0:
        work_size = (max(1, round(w * scale)), max(1, round(h * scale)))
        work_bgr = cv2.resize(img_bgr, work_size, interpolation=cv2.INTER_AREA)
    else:
        work_bgr = img_bgr

    work = work_bgr.astype(np.float32) / 255.0
    wh, ww = work.shape[:2]
    patch_size = 15 if min(wh, ww) >= 31 else 3

    # 1. 估计大气光
    dark = _dark_channel(work_bgr, patch_size)
    atmospheric = _estimate_atmospheric_light(work_bgr, dark)

    # 2. 估计并细化透射率
    normalized = work / atmospheric
    dark_norm = _dark_channel(normalized, patch_size)
    omega = 0.95
    transmission = 1.0 - omega * dark_norm
    gray = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    radius = max(8, min(60, min(wh, ww) // 8))
    transmission = _guided_filter(gray, transmission, radius, 1e-3)
    transmission = np.clip(transmission, 0.1, 1.0)
    if scale < 1.0:
        transmission = cv2.resize(transmission, (w, h), interpolation=cv2.INTER_LINEAR)

    # 3. 在原图上反解无雾图像，并按 strength 与原图融合
    full = img_bgr.astype(np.float32) / 255.0
    recovered = (full - atmospheric) / transmission[..., None] + atmospheric
    result = strength * recovered + (1.0 - strength) * full
    result = np.clip(result, 0.0, 1.0)
    return (result * 255.0 + 0.5).astype(np.uint8)


@router.post(
    "/dehaze",
    summary="暗通道先验去雾",
    response_class=Response,
    responses=_JPEG_RESPONSES,
)
async def dehaze(
    file: UploadFile = File(..., description="待处理的 JPEG/PNG 图片"),
    strength: float = Form(
        0.75,
        ge=0.0,
        le=1.0,
        description="去雾强度（0~1）：0 为原图，1 为完整暗通道先验结果",
    ),
):
    img = await _read_and_decode(file)
    result = await run_in_threadpool(dehaze_dark_channel, img, strength)
    return _jpeg_response(result)


def equalize_histogram(img_bgr: np.ndarray) -> np.ndarray:
    """在 YCrCb 色彩空间的亮度通道上做全局直方图均衡化。

    只均衡 Y 通道、保留 Cr/Cb 色度，避免三通道分别均衡造成的偏色。
    """
    ycrcb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2YCrCb)
    ycrcb[:, :, 0] = cv2.equalizeHist(ycrcb[:, :, 0])
    return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)


def sharpen_unsharp_mask(img_bgr: np.ndarray, amount: float = 1.0) -> np.ndarray:
    """非锐化掩模（Unsharp Mask）锐化。

    公式：``I_sharp = I + amount * (I - GaussianBlur(I))``，高斯 sigma 取 1.2。
    """
    if amount <= 0.0:
        return img_bgr.copy()
    blurred = cv2.GaussianBlur(img_bgr, (0, 0), sigmaX=1.2)
    return cv2.addWeighted(img_bgr, 1.0 + amount, blurred, -amount, 0)


def smooth_bilateral(img_bgr: np.ndarray, level: int = 1) -> np.ndarray:
    """保边平滑：双边滤波，level 1~5 映射到滤波直径与颜色/空间 sigma。

    相比高斯模糊，双边滤波在平滑噪声的同时保留明显边缘。
    """
    level = int(np.clip(level, 1, 5))
    d = 5 + 2 * level            # 邻域直径：7 ~ 15
    sigma_color = 20 + 20 * level  # 40 ~ 120
    sigma_space = 12 + 8 * level   # 20 ~ 52
    return cv2.bilateralFilter(img_bgr, d, sigma_color, sigma_space)


@router.post(
    "/equalize",
    summary="直方图均衡化",
    response_class=Response,
    responses=_JPEG_RESPONSES,
)
async def equalize(file: UploadFile = File(..., description="待处理的 JPEG/PNG 图片")):
    img = await _read_and_decode(file)
    result = await run_in_threadpool(equalize_histogram, img)
    return _jpeg_response(result)


@router.post(
    "/sharpen",
    summary="锐化（非锐化掩模）",
    response_class=Response,
    responses=_JPEG_RESPONSES,
)
async def sharpen(
    file: UploadFile = File(..., description="待处理的 JPEG/PNG 图片"),
    amount: float = Form(1.0, ge=0.0, le=5.0, description="锐化强度（0~5）"),
):
    img = await _read_and_decode(file)
    result = await run_in_threadpool(sharpen_unsharp_mask, img, amount)
    return _jpeg_response(result)


@router.post(
    "/smooth",
    summary="平滑（双边滤波）",
    response_class=Response,
    responses=_JPEG_RESPONSES,
)
async def smooth(
    file: UploadFile = File(..., description="待处理的 JPEG/PNG 图片"),
    level: int = Form(1, ge=1, le=5, description="平滑程度（1~5）"),
):
    img = await _read_and_decode(file)
    result = await run_in_threadpool(smooth_bilateral, img, level)
    return _jpeg_response(result)
