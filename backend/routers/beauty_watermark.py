import io
import cv2
import numpy as np
import mediapipe as mp
from PIL import Image, ImageDraw, ImageFont
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

router = APIRouter()
mp_face_mesh = mp.solutions.face_mesh

# MediaPipe FaceMesh 五官关键点索引（用于在美颜掩码中抠除五官，保留清晰度与原色）
LEFT_EYE_IDX = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
RIGHT_EYE_IDX = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
LEFT_EYEBROW_IDX = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
RIGHT_EYEBROW_IDX = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
OUTER_LIPS_IDX = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
PROTECTED_REGIONS = [LEFT_EYE_IDX, RIGHT_EYE_IDX, LEFT_EYEBROW_IDX, RIGHT_EYEBROW_IDX, OUTER_LIPS_IDX]


def decode_image(file_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(file_bytes, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(status_code=400, detail="无法解析上传的图片文件，请确认格式为 JPEG/PNG")
    return img


def encode_jpeg(img: np.ndarray) -> bytes:
    success, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    if not success:
        raise HTTPException(status_code=500, detail="图片编码失败")
    return buf.tobytes()


def load_font(font_size: int) -> ImageFont.ImageFont:
    font_candidates = [
        "msyh.ttc",          # Windows 微软雅黑
        "simhei.ttf",        # Windows 黑体
        "PingFang.ttc",      # macOS 苹方
        "STHeiti Light.ttc", # macOS 黑体
        "NotoSansCJK-Regular.ttc",
        "arial.ttf",
    ]
    for font_name in font_candidates:
        try:
            return ImageFont.truetype(font_name, font_size)
        except OSError:
            continue
    return ImageFont.load_default()


@router.post("/beauty", summary="人脸检测与局部美颜")
async def beauty_face(
    file: UploadFile = File(..., description="待处理的 JPEG/PNG 图片"),
    smooth_level: int = Form(3, ge=1, le=5, description="磨皮与美颜强度（1~5）"),
):
    raw_bytes = await file.read()
    img = decode_image(raw_bytes)
    h, w, _ = img.shape

    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    with mp_face_mesh.FaceMesh(
        static_image_mode=True,
        max_num_faces=5,
        refine_landmarks=True,
        min_detection_confidence=0.5,
    ) as face_mesh:
        results = face_mesh.process(rgb)

    if not results.multi_face_landmarks:
        return Response(
            content=raw_bytes,
            media_type=file.content_type or "image/jpeg",
            headers={"X-Face-Detected": "false"},
        )

    # 1. 构建仅覆盖人脸皮肤的掩码（外轮廓大核羽化，五官区域独立小核保护）
    face_mask = np.zeros((h, w), dtype=np.float32)
    protect_mask = np.zeros((h, w), dtype=np.float32)

    for landmarks in results.multi_face_landmarks:
        all_pts = np.array([[int(lm.x * w), int(lm.y * h)] for lm in landmarks.landmark])
        face_hull = cv2.convexHull(all_pts)
        cv2.fillConvexPoly(face_mask, face_hull, 1.0)

        for region_idx in PROTECTED_REGIONS:
            region_pts = np.array(
                [[int(landmarks.landmark[i].x * w), int(landmarks.landmark[i].y * h)] for i in region_idx]
            )
            region_hull = cv2.convexHull(region_pts)
            cv2.fillConvexPoly(protect_mask, region_hull, 1.0)

    outer_k = max(15, (min(h, w) // 45) | 1)
    face_mask = cv2.GaussianBlur(face_mask, (outer_k, outer_k), 0)
    protect_mask = cv2.GaussianBlur(protect_mask, (7, 7), 0)
    mask = np.clip(face_mask * (1.0 - protect_mask), 0.0, 1.0)[..., np.newaxis]

    # 2. 分辨率自适应双边滤波磨皮（上限 1200px，兼顾速度与皮肤细节）
    max_side = max(h, w)
    scale = 1200.0 / max_side if max_side > 1200 else 1.0
    if scale < 1.0:
        work_img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    else:
        work_img = img.copy()

    sigma_color = 15 + smooth_level * 15   # 30 ~ 90
    sigma_space = 12 + smooth_level * 10   # 22 ~ 62
    smoothed_work = cv2.bilateralFilter(work_img, d=15, sigmaColor=sigma_color, sigmaSpace=sigma_space)

    smoothed = (
        cv2.resize(smoothed_work, (w, h), interpolation=cv2.INTER_LINEAR)
        if scale < 1.0
        else smoothed_work
    )

    # 3. 局部美白提亮：LAB 空间提升亮度 L 通道，并微降 b 通道轻微去黄，肤色更通透自然
    lab = cv2.cvtColor(smoothed, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab[:, :, 0] = np.clip(lab[:, :, 0] + smooth_level * 3.0, 0, 255)   # 提亮：+3 ~ +15
    lab[:, :, 2] = np.clip(lab[:, :, 2] - smooth_level * 0.8, 0, 255)   # 去黄：-0.8 ~ -4.0
    bright_smoothed = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)

    # 4. 融合：1 档 23.5% ~ 5 档 77.5%，始终保留原图真实纹理，五官与背景完全不变
    alpha = 0.10 + smooth_level * 0.135
    blended_face = cv2.addWeighted(bright_smoothed, alpha, img, 1.0 - alpha, 0)
    output = (blended_face * mask + img * (1.0 - mask)).astype(np.uint8)

    return Response(
        content=encode_jpeg(output),
        media_type="image/jpeg",
        headers={"X-Face-Detected": "true"},
    )


@router.post("/watermark", summary="添加可见半透明水印")
async def add_watermark(
    file: UploadFile = File(..., description="待处理的 JPEG/PNG 图片"),
    text: str = Form("醒图工坊", description="水印文字"),
    opacity: int = Form(100, ge=0, le=255, description="透明度（0~255）"),
    position: str = Form(
        "bottom-right",
        description="水印位置：bottom-right / bottom-left / top-right / top-left / center",
    ),
):
    valid_positions = {"bottom-right", "bottom-left", "top-right", "top-left", "center"}
    if position not in valid_positions:
        raise HTTPException(
            status_code=400,
            detail=f"无效的 position 参数，必须为 {', '.join(sorted(valid_positions))} 之一",
        )

    raw_bytes = await file.read()
    try:
        base_img = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
    except Exception:
        raise HTTPException(status_code=400, detail="无法解析上传的图片文件，请确认格式为 JPEG/PNG")

    overlay = Image.new("RGBA", base_img.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(overlay)

    font_size = max(18, int(base_img.width * 0.032))
    font = load_font(font_size)

    bbox = draw.textbbox((0, 0), text, font=font)
    text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    margin = max(20, int(base_img.width * 0.025))

    pos_map = {
        "top-left": (margin, margin),
        "top-right": (base_img.width - text_w - margin, margin),
        "bottom-left": (margin, base_img.height - text_h - margin),
        "bottom-right": (base_img.width - text_w - margin, base_img.height - text_h - margin),
        "center": ((base_img.width - text_w) // 2 - bbox[0], (base_img.height - text_h) // 2 - bbox[1]),
    }
    x, y = pos_map[position]

    shadow_alpha = int(opacity * 0.45)
    draw.text((x + 2, y + 2), text, font=font, fill=(0, 0, 0, shadow_alpha))
    draw.text((x, y), text, font=font, fill=(255, 255, 255, opacity))

    combined = Image.alpha_composite(base_img, overlay).convert("RGB")
    out_buf = io.BytesIO()
    combined.save(out_buf, format="JPEG", quality=95)

    return Response(content=out_buf.getvalue(), media_type="image/jpeg")

