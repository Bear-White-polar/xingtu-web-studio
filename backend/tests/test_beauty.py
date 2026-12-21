from __future__ import annotations

import hashlib
import json

import cv2
import numpy as np
import pytest

from services.beauty import (
    BEAUTY_LIMITS,
    BeautyParams,
    _ellipse_mask,
    _geometry,
    _nose_sculpt_delta,
    _warp_eye,
    apply_beauty,
)
from services.face_detection import detect_faces


def post_beauty(client, raw: bytes, face_params=None, **params):
    data = {key: str(value) for key, value in params.items()}
    if face_params is not None:
        data["face_params"] = face_params if isinstance(face_params, str) else json.dumps(face_params)
    return client.post(
        "/api/beauty",
        files={"file": ("portrait.png", raw, "image/png")},
        data=data,
    )


def decode(response) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
    assert image is not None
    return image


def _allowed_face_rois(faces, width, height):
    """与 services.beauty._face_roi 相同的局部处理范围，用来核查框外像素不变。"""
    allowed = np.zeros((height, width), bool)
    for face in faces:
        box = face["box"]
        pad = int(round(max(box["width"], box["height"]) * 0.10)) + 8
        x1 = max(0, int(box["x"]) - pad)
        y1 = max(0, int(box["y"]) - pad)
        x2 = min(width, int(box["x"] + box["width"]) + pad)
        y2 = min(height, int(box["y"] + box["height"]) + pad)
        allowed[y1:y2, x1:x2] = True
    return allowed


def _cheek_core(image_shape, face):
    """取双颊椭圆的核心区域评估肤质指标，避开眼、唇、发际线等高频边缘。"""
    landmarks = face["landmarks"]
    right_eye = np.asarray(landmarks["right_eye"], np.float32)
    left_eye = np.asarray(landmarks["left_eye"], np.float32)
    distance = max(float(np.linalg.norm(left_eye - right_eye)), 4.0)
    eye_mid = (right_eye + left_eye) * 0.5
    mask = np.zeros(image_shape[:2], np.float32)
    for sign in (-1, 1):
        center = tuple(eye_mid + np.asarray([sign * 0.62 * distance, 0.56 * distance], np.float32))
        mask = np.maximum(mask, _ellipse_mask(mask.shape, center, (0.45 * distance, 0.30 * distance), 0.0, 0.40))
    return mask > 0.6


def test_zero_parameters_return_same_pixels_as_lossless_png(client, triptych_bytes, triptych_bgr):
    response = post_beauty(client, triptych_bytes)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-face-detected"] == "true"
    assert response.headers["x-face-count"] == "3"
    assert np.array_equal(decode(response), triptych_bgr)


def test_no_face_returns_input_unchanged_and_reports_false(client):
    blank = np.full((180, 240, 3), (12, 150, 220), np.uint8)
    ok, encoded = cv2.imencode(".png", blank)
    assert ok
    response = post_beauty(client, encoded.tobytes(), smooth=80, whiten=80, eye_size=25, lip_color=70)
    assert response.status_code == 200
    assert response.headers["x-face-detected"] == "false"
    assert response.headers["x-face-count"] == "0"
    assert np.array_equal(decode(response), blank)


def test_beauty_only_changes_face_local_rois_and_not_background(portrait_bgr):
    width, height = 512, 512
    faces = detect_faces(portrait_bgr)["faces"]
    out = apply_beauty(
        portrait_bgr,
        BeautyParams(
            smooth=100, whiten=100, eye_size=40, under_eye=100,
            cheek_tone=70, lashes=100, lip_color=100, nose_bridge=80,
        ),
        faces,
    )
    allowed = _allowed_face_rois(faces, width, height)
    assert not np.array_equal(out, portrait_bgr)
    # 脸部 ROI 以外的像素（包括制服、旗帜、背景）逐像素完全相同。
    assert np.array_equal(out[~allowed], portrait_bgr[~allowed])
    assert np.array_equal(out[:40, :40], portrait_bgr[:40, :40])
    assert np.array_equal(out[220:, :], portrait_bgr[220:, :])


def test_smooth_reduces_skin_texture_without_whitening_target(portrait_bgr):
    faces = detect_faces(portrait_bgr)["faces"]
    base = portrait_bgr.astype(np.float32)
    smoothed = apply_beauty(portrait_bgr, BeautyParams(smooth=100), faces).astype(np.float32)
    changed = np.any(smoothed != base, axis=2)
    assert changed.sum() > 500
    cheeks = _cheek_core(portrait_bgr.shape, faces[0])
    assert cheeks.sum() > 100
    base_gray = cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    smooth_gray = cv2.cvtColor(smoothed.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    base_detail = base_gray - cv2.GaussianBlur(base_gray, (0, 0), 1.0)
    smooth_detail = smooth_gray - cv2.GaussianBlur(smooth_gray, (0, 0), 1.0)
    # 高频纹理明显降低。
    assert smooth_detail[cheeks].std() < 0.72 * base_detail[cheeks].std()
    # 磨皮这一项不承担整体提亮任务。
    base_l = cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2LAB)[..., 0][cheeks].astype(np.float32)
    smooth_l = cv2.cvtColor(smoothed.astype(np.uint8), cv2.COLOR_BGR2LAB)[..., 0][cheeks].astype(np.float32)
    assert abs(float(smooth_l.mean() - base_l.mean())) < 1.5


def test_whiten_brightens_without_blurring_skin_texture(portrait_bgr):
    faces = detect_faces(portrait_bgr)["faces"]
    whitened = apply_beauty(portrait_bgr, BeautyParams(whiten=100), faces)
    changed = np.any(whitened != portrait_bgr, axis=2)
    assert changed.sum() > 500
    cheeks = _cheek_core(portrait_bgr.shape, faces[0])
    base_lab = cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    white_lab = cv2.cvtColor(whitened, cv2.COLOR_BGR2LAB).astype(np.float32)
    assert float(white_lab[..., 0][cheeks].mean() - base_lab[..., 0][cheeks].mean()) > 3.0
    assert float(white_lab[..., 2][cheeks].mean()) < float(base_lab[..., 2][cheeks].mean())

    base_gray = cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    white_gray = cv2.cvtColor(whitened, cv2.COLOR_BGR2GRAY).astype(np.float32)
    base_detail = base_gray - cv2.GaussianBlur(base_gray, (0, 0), 1.0)
    white_detail = white_gray - cv2.GaussianBlur(white_gray, (0, 0), 1.0)
    # 美白不做双边/高斯平滑，细节的对比度保持在原量级。
    assert white_detail[cheeks].std() > 0.88 * base_detail[cheeks].std()

    # 两项控制确实走不同通路：结果不同，且不等于各自独立结果简单相加。
    smooth_only = apply_beauty(portrait_bgr, BeautyParams(smooth=100), faces)
    white_only = whitened
    both = apply_beauty(portrait_bgr, BeautyParams(smooth=100, whiten=100), faces)
    assert not np.array_equal(smooth_only, white_only)
    assert not np.array_equal(both, smooth_only)
    assert not np.array_equal(both, white_only)


@pytest.mark.parametrize("name", list(BEAUTY_LIMITS))
def test_each_parameter_has_an_independent_visible_effect(name, portrait_bgr):
    faces = detect_faces(portrait_bgr)["faces"]
    high = BEAUTY_LIMITS[name][1]
    baseline = beauty_output(portrait_bgr, faces)
    result = beauty_output(portrait_bgr, faces, **{name: high})
    changed = np.count_nonzero(np.any(result != baseline, axis=2))
    assert changed > 80, f"{name}={high} 只改动了 {changed} 个像素"
    # 单个参数不能越界修改背景。
    allowed = _allowed_face_rois(faces, portrait_bgr.shape[1], portrait_bgr.shape[0])
    assert np.array_equal(result[~allowed], baseline[~allowed])


def beauty_output(image, faces, **params):
    return apply_beauty(image, BeautyParams(**params), faces)


@pytest.mark.parametrize("name", ["eye_size", "cheek_tone", "nose_bridge"])
def test_signed_parameters_also_work_toward_the_negative_direction(name, portrait_bgr):
    faces = detect_faces(portrait_bgr)["faces"]
    low = BEAUTY_LIMITS[name][0]
    result = beauty_output(portrait_bgr, faces, **{name: low})
    changed = np.count_nonzero(np.any(result != portrait_bgr, axis=2))
    assert changed > 80


def test_endpoint_is_byte_deterministic_and_returns_to_same_value_exactly(client, triptych_bytes):
    original = dict(smooth=28, whiten=35, eye_size=16, under_eye=36,
                    cheek_tone=14, lashes=22, lip_color=30, nose_bridge=18)
    first = post_beauty(client, triptych_bytes, **original)
    assert first.status_code == 200
    assert first.headers["content-type"] == "image/png"
    digest_first = hashlib.sha256(first.content).hexdigest()

    # 重复输入也必须完全相同，不能有随机噪声/随机顺序。
    repeated = post_beauty(client, triptych_bytes, **original)
    assert repeated.content == first.content

    higher = dict(original, smooth=85, whiten=90, lip_color=75)
    changed = post_beauty(client, triptych_bytes, **higher)
    assert changed.status_code == 200
    assert changed.content != first.content

    # 28→85→28 的往返：无损 PNG 响应逐字节一致，而不是“肉眼差不多”。
    returned = post_beauty(client, triptych_bytes, **original)
    assert returned.content == first.content
    assert hashlib.sha256(returned.content).hexdigest() == digest_first


@pytest.mark.parametrize(
    "field,value",
    [("smooth", 101), ("whiten", -1), ("eye_size", 51), ("under_eye", -1), ("cheek_tone", -101), ("nose_bridge", 101)],
)
def test_beauty_endpoint_rejects_out_of_range_values(client, portrait_bytes, field, value):
    response = post_beauty(client, portrait_bytes, **{field: value})
    assert response.status_code == 422


def test_invalid_beauty_upload_is_400(client):
    response = post_beauty(client, b"not-an-image", smooth=10)
    assert response.status_code == 400


def test_basic_algorithms_do_not_mutate_inputs(portrait_bgr):
    before = portrait_bgr.copy()
    faces = detect_faces(portrait_bgr)["faces"]
    apply_beauty(portrait_bgr, BeautyParams(smooth=80, whiten=50, eye_size=20), faces)
    assert np.array_equal(portrait_bgr, before)


def test_per_face_parameters_only_modify_the_selected_people(client, triptych_bytes, triptych_bgr):
    faces = detect_faces(triptych_bgr)["faces"]
    per_face = {
        "1": {"smooth": 100, "whiten": 80},
        "3": {"eye_size": 30, "lip_color": 80, "nose_bridge": 50},
    }
    response = post_beauty(client, triptych_bytes, face_params=per_face)
    assert response.status_code == 200
    assert response.headers["x-face-count"] == "3"
    output = decode(response)
    changed = np.any(output != triptych_bgr, axis=2)

    counts = []
    for face in faces:
        box = face["box"]
        counts.append(int(changed[box["y"]:box["y"] + box["height"], box["x"]:box["x"] + box["width"]].sum()))
    # 人脸 1、3 各有变化；未列入 face_params 的中间人脸逐像素保持原图。
    assert counts[0] > 100 and counts[2] > 100
    assert counts[1] == 0
    assert np.array_equal(output[:, 280:560], triptych_bgr[:, 280:560])

    # 给同一张脸不同参数，结果必须不同；与“所有脸同一组参数”的结果也不同。
    swapped = decode(post_beauty(client, triptych_bytes, face_params={"1": per_face["3"], "3": per_face["1"]}))
    assert not np.array_equal(output, swapped)
    global_all = decode(post_beauty(client, triptych_bytes, smooth=100, whiten=80))
    assert not np.array_equal(output, global_all)


def test_per_face_zero_parameters_are_identity_and_do_not_process_other_faces(client, triptych_bytes, triptych_bgr):
    response = post_beauty(client, triptych_bytes, face_params={"1": {"smooth": 0}, "2": {}, "3": {"whiten": 0}})
    assert response.status_code == 200
    assert np.array_equal(decode(response), triptych_bgr)


@pytest.mark.parametrize(
    "bad_payload",
    [
        "{bad json",
        "[]",
        "{}",
        '{"x": {"smooth": 10}}',
        '{"1": 10}',
        '{"1": {"smooth": 10, "unknown": 1}}',
        '{"1": {"smooth": 101}}',
        '{"1": {"cheek_texture": 20}}',
    ],
)
def test_per_face_payload_rejects_invalid_shape_or_unknown_removed_parameter(client, triptych_bytes, bad_payload):
    response = post_beauty(client, triptych_bytes, face_params=bad_payload)
    assert response.status_code == 422


def test_per_face_payload_rejects_unknown_face_id(client, triptych_bytes):
    response = post_beauty(client, triptych_bytes, face_params={"99": {"smooth": 20}})
    assert response.status_code == 422
    assert "不存在的人脸" in response.json()["detail"]


def test_eye_warp_positive_enlarges_and_negative_shrinks_local_content():
    # 黑色底上放一个居中的白色小矩形；正形变应扩大它，负形变应缩小它。
    image = np.zeros((101, 101, 3), np.uint8)
    cv2.rectangle(image, (40, 41), (60, 59), (255, 255, 255), -1)
    before_area = int(np.count_nonzero(image[..., 0]))
    enlarged = image.copy()
    shrunk = image.copy()
    _warp_eye(enlarged, (50.0, 50.0), (35.0, 28.0), 0.0, 0.30, 0.425)
    _warp_eye(shrunk, (50.0, 50.0), (35.0, 28.0), 0.0, -0.30, -0.425)
    enlarged_area = int(np.count_nonzero(enlarged[..., 0] > 127))
    shrunk_area = int(np.count_nonzero(shrunk[..., 0] > 127))
    assert enlarged_area > before_area * 1.45
    assert shrunk_area < before_area * 0.70
    enlarged_rows = np.where(enlarged[50, :, 0] > 127)[0]
    shrunk_rows = np.where(shrunk[50, :, 0] > 127)[0]
    assert len(enlarged_rows) > len(shrunk_rows) + 8
    assert np.array_equal(enlarged[:8, :8], image[:8, :8])


def test_nose_bridge_positive_reinforces_existing_highlight_and_negative_flattens(portrait_bgr):
    faces = detect_faces(portrait_bgr)["faces"]
    face = faces[0]
    geo = _geometry(face)
    center = np.round(geo["eye_mid"] + 0.5 * (geo["nose_tip"] - geo["eye_mid"])).astype(int)
    x, y = int(center[0]), int(center[1])
    base_l = cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32)
    positive_image = apply_beauty(portrait_bgr, BeautyParams(nose_bridge=100), faces)
    negative_image = apply_beauty(portrait_bgr, BeautyParams(nose_bridge=-100), faces)
    positive = cv2.cvtColor(positive_image, cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32)
    negative = cv2.cvtColor(negative_image, cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32)
    # 中央本来就是自然高光：正值顺着高光提亮，负值把它压向局部均值、变得更平。
    assert float((positive - base_l)[y-1:y+2, x-1:x+2].mean()) > 2
    assert float((negative - base_l)[y-1:y+2, x-1:x+2].mean()) < -1
    assert np.count_nonzero(np.any(positive_image != portrait_bgr, axis=2)) > 300


def test_nose_sculpt_respects_existing_light_direction_instead_of_fixed_sides():
    # 模拟一束从画面左侧照来的光：鼻梁偏左有自然高光，右侧已经处于阴影。
    geo = {"eye_mid": np.asarray([80.0, 45.0], np.float32), "nose_tip": np.asarray([80.0, 100.0], np.float32), "eye_distance": 40.0}
    # 161 列使左右镜像轴正好穿过 x=80，和鼻梁中心重合，便于逐像素比较对称性。
    yy, xx = np.mgrid[0:160, 0:161].astype(np.float32)
    luminance = (
        170.0
        + 26.0 * np.exp(-((xx - 77.0) ** 2) / 30.0 - ((yy - 78.0) ** 2) / 520.0)
        - 22.0 * np.exp(-((xx - 87.0) ** 2) / 16.0 - ((yy - 78.0) ** 2) / 480.0)
    )
    skin = np.ones_like(luminance, np.float32)
    positive, mask = _nose_sculpt_delta(luminance, geo, skin, 100)
    negative, _ = _nose_sculpt_delta(luminance, geo, skin, -100)
    chosen = mask > 0.25
    # 只增强已有亮部/暗部：亮的地方增亮，原本的暗侧进一步压暗。
    assert positive[chosen].max() > 1.5
    assert positive[chosen].min() < -1.0
    # 正值不能把本来受光、高于局部基准的区域当作“阴影”压暗。
    local = cv2.GaussianBlur(luminance, (0, 0), 1.8)
    reference = float((local * mask).sum() / mask.sum())
    lit_side = chosen & (luminance > reference + 2.0)
    assert float(positive[lit_side].min()) >= -1e-4
    # 负值只压缩原有明暗差，不翻转高光与阴影，所以局部方差下降。
    assert float(np.std((luminance + negative)[chosen])) < float(np.std(luminance[chosen]))
    assert float(np.std((luminance + positive)[chosen])) > float(np.std(luminance[chosen]))

    # 把受光方向左右镜像，响应也应镜像；不存在固定“左边/右边一定是阴影”。
    flipped_luminance = luminance[:, ::-1].copy()
    flipped_delta, flipped_mask = _nose_sculpt_delta(flipped_luminance, geo, skin, 100)
    flipped_delta = flipped_delta[:, ::-1]
    core = (mask > 0.6) & (flipped_mask[:, ::-1] > 0.6)
    assert float(np.corrcoef(positive[core], flipped_delta[core])[0, 1]) > 0.995
    # 每一处增强/压暗方向都一致，没有哪一侧被固定反转。
    assert not np.any(positive[core] * flipped_delta[core] < 0)
