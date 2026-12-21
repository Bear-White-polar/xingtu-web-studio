"""基于 OpenCV YuNet 的多人脸检测与五点定位。

YuNet 是 OpenCV Zoo 提供的轻量 ONNX 模型（MIT License），只负责检测，
不会修改图像。它返回人脸框、置信度和双眼/鼻尖/嘴角五个关键点，既用于
前端绘制检测框，也为局部美颜提供器官位置，不再依赖 MediaPipe。
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

MODEL_PATH = (
    Path(__file__).resolve().parent.parent
    / "models"
    / "face_detection_yunet_2023mar.onnx"
)
MODEL_NAME = "OpenCV YuNet 2023mar"
DETECTION_MAX_SIDE = 1600
SCORE_THRESHOLD = 0.68
NMS_THRESHOLD = 0.30
TOP_K = 5000
# 过滤整张图里占比极小的误检（例如背景里的装饰物）；正常合影中的小人脸仍保留。
MIN_AREA_RATIO = 0.008

_LANDMARK_NAMES = (
    "right_eye",
    "left_eye",
    "nose_tip",
    "mouth_right",
    "mouth_left",
)


def _scale_point(x: float, y: float, scale: float, width: int, height: int) -> list[float]:
    return [
        round(float(np.clip(x / scale, 0, width - 1)), 2),
        round(float(np.clip(y / scale, 0, height - 1)), 2),
    ]


def detect_faces(image_bgr: np.ndarray) -> dict[str, Any]:
    """检测 BGR 图像中的所有人脸，坐标以输入图像像素为单位。

    对小图不做放大；对超过 1600 像素的图先缩放检测，再把坐标映射回原图。
    检测顺序按人脸中心从左到右，保证同一图像多次调用编号一致。
    """

    started = time.perf_counter()
    height, width = image_bgr.shape[:2]
    faces: list[dict[str, Any]] = []

    if height >= 20 and width >= 20:
        if not MODEL_PATH.is_file():
            raise RuntimeError(f"缺少人脸检测模型：{MODEL_PATH}")

        scale = min(1.0, DETECTION_MAX_SIDE / max(height, width))
        if scale < 1.0:
            work = cv2.resize(
                image_bgr,
                (max(1, round(width * scale)), max(1, round(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            work = image_bgr

        work_h, work_w = work.shape[:2]
        detector = cv2.FaceDetectorYN.create(
            str(MODEL_PATH),
            "",
            (work_w, work_h),
            SCORE_THRESHOLD,
            NMS_THRESHOLD,
            TOP_K,
        )
        _, rows = detector.detect(work)

        if rows is not None:
            for row in np.asarray(rows, dtype=np.float32):
                x, y, box_w, box_h = (float(v) for v in row[:4])
                score = float(row[14])

                # 原始框可能越出图像边界；展示与实际处理均使用可见区域。
                x1 = int(np.clip(round(x), 0, width))
                y1 = int(np.clip(round(y), 0, height))
                x2 = int(np.clip(round(x + box_w), 0, width))
                y2 = int(np.clip(round(y + box_h), 0, height))
                clipped_w, clipped_h = x2 - x1, y2 - y1
                if clipped_w <= 0 or clipped_h <= 0:
                    continue
                if (clipped_w * clipped_h) / float(width * height) < MIN_AREA_RATIO:
                    continue

                landmarks = {
                    name: _scale_point(float(row[4 + 2 * i]), float(row[5 + 2 * i]), scale, width, height)
                    for i, name in enumerate(_LANDMARK_NAMES)
                }
                faces.append(
                    {
                        "id": 0,
                        "box": {
                            "x": x1,
                            "y": y1,
                            "width": clipped_w,
                            "height": clipped_h,
                        },
                        "score": round(score, 4),
                        "landmarks": landmarks,
                    }
                )

    faces.sort(key=lambda face: face["box"]["x"] + face["box"]["width"] / 2)
    for index, face in enumerate(faces, start=1):
        face["id"] = index

    return {
        "faces": faces,
        "count": len(faces),
        "image": {"width": width, "height": height},
        "model": MODEL_NAME,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
    }
