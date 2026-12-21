"""人脸检测、局部美颜与底栏水印接口。"""

from __future__ import annotations

import json
import time
from datetime import datetime

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from services.beauty import BEAUTY_LIMITS, BeautyParams, apply_beauty
from services.face_detection import detect_faces
from services.watermark import DEFAULT_BRAND, WatermarkOptions, watermark_bytes

router = APIRouter()
MAX_UPLOAD_BYTES = 30 * 1024 * 1024


async def _read_upload(file: UploadFile) -> bytes:
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="上传的文件为空")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="图片文件过大（上限 30 MB）")
    return raw


def decode_image(raw: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=400, detail="无法解析上传的图片，请确认格式为 JPEG/PNG/WebP")
    return image


def encode_png(image: np.ndarray) -> bytes:
    ok, buffer = cv2.imencode(".png", image)
    if not ok:
        raise HTTPException(status_code=500, detail="PNG 编码失败")
    return buffer.tobytes()


def parse_face_params(payload: str | None) -> dict[int, BeautyParams] | None:
    """解析可选的按人脸参数 JSON：``{"1": {"smooth": 30}, "3": {...}}``。"""

    if payload is None or not payload.strip():
        return None
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="face_params 不是合法 JSON") from exc
    if not isinstance(data, dict) or not data:
        raise HTTPException(status_code=422, detail="face_params 必须是非空对象：{人脸ID: 参数对象}")

    parsed: dict[int, BeautyParams] = {}
    for raw_id, raw_values in data.items():
        try:
            face_id = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"无效的人脸 ID：{raw_id}") from exc
        if face_id < 1 or str(face_id) != str(raw_id).strip():
            raise HTTPException(status_code=422, detail=f"无效的人脸 ID：{raw_id}")
        if not isinstance(raw_values, dict):
            raise HTTPException(status_code=422, detail=f"人脸 {face_id} 的参数必须是对象")
        unknown = set(raw_values) - set(BEAUTY_LIMITS)
        if unknown:
            raise HTTPException(status_code=422, detail=f"人脸 {face_id} 含未知参数：{', '.join(sorted(unknown))}")
        try:
            parsed[face_id] = BeautyParams(**raw_values)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"人脸 {face_id} 的参数无效：{exc}") from exc
    return parsed


@router.post("/faces/detect", summary="检测每张人脸并返回坐标与五点关键点")
async def faces_detect(file: UploadFile = File(..., description="待检测的图片")):
    """只分析图片，不修改图片像素；返回的框可直接叠加在前端画布上。"""

    image = await run_in_threadpool(decode_image, await _read_upload(file))
    return await run_in_threadpool(detect_faces, image)


@router.post("/beauty", summary="人脸检测与可复现的局部美颜")
async def beauty_face(
    file: UploadFile = File(..., description="待处理的 JPEG/PNG/WebP 图片"),
    smooth: int = Form(0, ge=0, le=100, description="磨皮 0~100：只做皮肤保边平滑"),
    whiten: int = Form(0, ge=0, le=100, description="美白 0~100：只做局部肤色提亮/去黄"),
    eye_size: int = Form(0, ge=-50, le=50, description="眼睛大小 -50~50：局部径向形变"),
    under_eye: int = Form(0, ge=0, le=100, description="眼下阴影 0~100：暗部提亮"),
    cheek_tone: int = Form(0, ge=-100, le=100, description="脸颊色差 -100~100：减弱泛红/增加红润"),
    lashes: int = Form(0, ge=0, le=100, description="眼睑与睫毛 0~100：眼周局部清晰度"),
    lip_color: int = Form(0, ge=0, le=100, description="嘴唇颜色 0~100：唇部红色分量与明度"),
    nose_bridge: int = Form(0, ge=-100, le=100, description="鼻梁立体度 -100~100：明暗塑形，不改骨骼位置"),
    face_params: str | None = Form(
        None,
        max_length=16000,
        description='可选的分人参数 JSON，如 {"1":{"smooth":30},"3":{"whiten":40}}；只处理列出的脸',
    ),
):
    """每次从同一基底计算；可按 face_params 给每张脸不同参数，输出无损 PNG。"""

    started = time.perf_counter()
    raw = await _read_upload(file)
    image = await run_in_threadpool(decode_image, raw)
    params = BeautyParams(
        smooth=smooth,
        whiten=whiten,
        eye_size=eye_size,
        under_eye=under_eye,
        cheek_tone=cheek_tone,
        lashes=lashes,
        lip_color=lip_color,
        nose_bridge=nose_bridge,
    )
    per_face = parse_face_params(face_params)

    def process() -> tuple[dict, bytes]:
        detection = detect_faces(image)
        faces = detection["faces"]
        if not faces:
            output = image.copy()
        elif per_face is None:
            output = image.copy() if params.is_identity else apply_beauty(image, params, faces)
        else:
            known_ids = {int(face["id"]) for face in faces}
            unknown_ids = sorted(set(per_face) - known_ids)
            if unknown_ids:
                raise HTTPException(status_code=422, detail=f"face_params 引用了不存在的人脸 ID：{unknown_ids}")
            active = {face_id: value for face_id, value in per_face.items() if not value.is_identity}
            output = apply_beauty(image, params, faces, active) if active else image.copy()
        return detection, encode_png(output)

    detection, png = await run_in_threadpool(process)
    count = detection["count"]
    elapsed = round((time.perf_counter() - started) * 1000, 2)
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "X-Face-Detected": "true" if count else "false",
            "X-Face-Count": str(count),
            "X-Processing-Ms": str(elapsed),
            "Cache-Control": "no-store",
        },
    )


@router.post("/watermark", summary="生成底部纯文字水印（无损 PNG）")
async def add_watermark(
    file: UploadFile = File(..., description="待处理的 JPEG/PNG/WebP 图片"),
    brand_text: str = Form(DEFAULT_BRAND, min_length=1, max_length=48, description="主水印文字，默认“醒图工坊”"),
    opacity: int = Form(90, ge=30, le=100, description="水印文字的不透明度 30~100（百分比）"),
    show_date: bool = Form(False, description="是否在主水印下方添加生成日期小字"),
    date: str = Form("", max_length=24, description="生成日期，如 2026-12-20；留空则使用服务器当天日期"),
    show_capture: bool = Form(False, description="是否添加手动填写的拍摄时间与地点小字"),
    captured_at: str = Form("", max_length=32, description="拍摄时间（用户填写，文本）"),
    location: str = Form("", max_length=32, description="拍摄地点（用户填写，文本）"),
):
    """只在底部叠加文字字形，不绘制底栏/阴影；拍摄信息由用户填写，不读取 EXIF。"""

    raw = await _read_upload(file)
    if not brand_text.strip():
        raise HTTPException(status_code=422, detail="水印内容不能为空")
    if show_date and not date.strip():
        date = datetime.now().strftime("%Y-%m-%d")
    try:
        options = WatermarkOptions(
            brand_text=brand_text,
            opacity=opacity,
            show_date=show_date,
            date=date,
            show_capture=show_capture,
            captured_at=captured_at,
            location=location,
        )
        png = await run_in_threadpool(watermark_bytes, raw, options)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"无法处理图片或水印参数：{exc}") from exc
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "no-store"})
