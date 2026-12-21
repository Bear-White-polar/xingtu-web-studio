"""可复现、只作用于人脸的局部美颜算法。

坐标来自 YuNet 的五点定位，区域采用眼睛、鼻尖、嘴角构造的椭圆/多边形，
无需 MediaPipe FaceMesh。所有控件都以“从同一张基底重新计算”为设计前提：

* smooth  只做保边磨皮，不改变整体亮度目标；
* whiten  只做肤色提亮/去黄，不模糊纹理；
* 其余参数分别修改眼周、脸颊、嘴唇、鼻梁的局部明暗、色彩或几何。

同一输入、同一参数始终得到同一输出；任意参数为 0 时该项完全跳过。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

import cv2
import numpy as np

BEAUTY_LIMITS: dict[str, tuple[int, int]] = {
    "smooth": (0, 100),
    "whiten": (0, 100),
    "eye_size": (-50, 50),
    "under_eye": (0, 100),
    "cheek_tone": (-100, 100),
    "lashes": (0, 100),
    "lip_color": (0, 100),
    "nose_bridge": (-100, 100),
}


@dataclass(frozen=True)
class BeautyParams:
    smooth: int = 0
    whiten: int = 0
    eye_size: int = 0
    under_eye: int = 0
    cheek_tone: int = 0
    lashes: int = 0
    lip_color: int = 0
    nose_bridge: int = 0

    def __post_init__(self) -> None:
        for name, (low, high) in BEAUTY_LIMITS.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"{name} 必须是整数")
            if not low <= int(value) <= high:
                raise ValueError(f"{name} 超出范围 [{low}, {high}]：{value}")

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> "BeautyParams":
        return cls(**{name: int(values.get(name, 0)) for name in BEAUTY_LIMITS})

    @property
    def is_identity(self) -> bool:
        return all(getattr(self, name) == 0 for name in BEAUTY_LIMITS)

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


def _ellipse_mask(
    shape: tuple[int, int],
    center: tuple[float, float],
    radii: tuple[float, float],
    angle: float = 0.0,
    feather: float = 0.30,
) -> np.ndarray:
    """抗锯齿实心椭圆，再按短半轴比例高斯羽化，返回值位于 [0, 1]。"""

    height, width = shape
    mask = np.zeros((height, width), np.float32)
    rx, ry = max(1.0, float(radii[0])), max(1.0, float(radii[1]))
    cv2.ellipse(
        mask,
        (int(round(center[0])), int(round(center[1]))),
        (int(round(rx)), int(round(ry))),
        float(angle),
        0,
        360,
        1.0,
        thickness=-1,
        lineType=cv2.LINE_AA,
    )
    if feather > 0:
        sigma = max(0.65, min(rx, ry) * feather)
        mask = cv2.GaussianBlur(mask, (0, 0), sigmaX=sigma, sigmaY=sigma)
    return np.clip(mask, 0.0, 1.0)


def _face_roi(face: dict[str, Any], width: int, height: int) -> tuple[int, int, int, int]:
    box = face["box"]
    pad = int(round(max(box["width"], box["height"]) * 0.10)) + 8
    return (
        max(0, int(box["x"]) - pad),
        max(0, int(box["y"]) - pad),
        min(width, int(box["x"] + box["width"]) + pad),
        min(height, int(box["y"] + box["height"]) + pad),
    )


def _geometry(face: dict[str, Any]) -> dict[str, Any]:
    marks = face["landmarks"]
    right_eye = np.asarray(marks["right_eye"], np.float32)
    left_eye = np.asarray(marks["left_eye"], np.float32)
    nose_tip = np.asarray(marks["nose_tip"], np.float32)
    mouth_right = np.asarray(marks["mouth_right"], np.float32)
    mouth_left = np.asarray(marks["mouth_left"], np.float32)
    eye_delta = left_eye - right_eye
    eye_distance = max(float(np.linalg.norm(eye_delta)), 4.0)
    mouth_delta = mouth_left - mouth_right
    mouth_distance = max(float(np.linalg.norm(mouth_delta)), 3.0)
    ex, ey = eye_delta / eye_distance
    # 图像坐标 y 向下，因此 (ey, -ex) 是垂直于双眼连线、指向额头方向的法向量。
    up = np.asarray([ey, -ex], np.float32)
    return {
        "right_eye": right_eye,
        "left_eye": left_eye,
        "nose_tip": nose_tip,
        "mouth_right": mouth_right,
        "mouth_left": mouth_left,
        "eye_mid": (right_eye + left_eye) * 0.5,
        "eye_distance": eye_distance,
        "mouth_distance": mouth_distance,
        "eye_angle": float(np.degrees(np.arctan2(eye_delta[1], eye_delta[0]))),
        "mouth_angle": float(np.degrees(np.arctan2(mouth_delta[1], mouth_delta[0]))),
        "mouth_mid": (mouth_right + mouth_left) * 0.5,
        "up": up,
    }


def _roi_geometry(face: dict[str, Any], roi: tuple[int, int, int, int]) -> dict[str, Any]:
    x1, y1, _, _ = roi
    offset = np.asarray([x1, y1], np.float32)
    raw = _geometry(face)
    geo: dict[str, Any] = {}
    for key in ("right_eye", "left_eye", "nose_tip", "mouth_right", "mouth_left", "eye_mid", "mouth_mid"):
        geo[key] = raw[key] - offset
    for key in ("eye_distance", "mouth_distance", "eye_angle", "mouth_angle"):
        geo[key] = raw[key]
    geo["up"] = raw["up"]
    return geo


def _skin_mask(
    roi_bgr: np.ndarray,
    local_geo: dict[str, Any],
    roi: tuple[int, int, int, int],
    face: dict[str, Any],
) -> np.ndarray:
    """脸部轮廓 × 肤色似然 × (1 - 眼/眉/唇保护)，边缘羽化。"""

    h, w = roi_bgr.shape[:2]
    box = face["box"]
    fx, fy, fw, fh = box["x"], box["y"], box["width"], box["height"]
    rx1, ry1 = roi[:2]
    outline = np.asarray(
        [
            (0.24, 0.09),
            (0.50, 0.035),
            (0.76, 0.09),
            (0.97, 0.36),
            (0.93, 0.58),
            (0.82, 0.80),
            (0.64, 0.94),
            (0.50, 0.985),
            (0.36, 0.94),
            (0.18, 0.80),
            (0.07, 0.58),
            (0.03, 0.36),
        ],
        np.float32,
    )
    outline[:, 0] = (fx + outline[:, 0] * fw - rx1) * 16
    outline[:, 1] = (fy + outline[:, 1] * fh - ry1) * 16
    polygon = np.zeros((h, w), np.float32)
    cv2.fillPoly(polygon, [np.round(outline).astype(np.int32)], 1.0, lineType=cv2.LINE_AA, shift=4)
    sigma = max(1.0, min(fw, fh) * 0.040)
    polygon = cv2.GaussianBlur(polygon, (0, 0), sigmaX=sigma, sigmaY=sigma)

    # YCrCb 肤色门控：宽范围容纳不同肤色，只用来剔除超出轮廓的头发/背景。
    ycrcb = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2YCrCb)
    y, cr, cb = ycrcb[..., 0], ycrcb[..., 1], ycrcb[..., 2]
    skin_color = ((y >= 32) & (cr >= 128) & (cr <= 188) & (cb >= 65) & (cb <= 142)).astype(np.float32)
    skin_color = cv2.GaussianBlur(skin_color, (0, 0), sigmaX=max(0.8, sigma * 0.35), sigmaY=max(0.8, sigma * 0.35))

    dist = local_geo["eye_distance"]
    protect = np.zeros((h, w), np.float32)
    for eye in (local_geo["right_eye"], local_geo["left_eye"]):
        protect = np.maximum(
            protect,
            _ellipse_mask((h, w), tuple(eye), (0.21 * dist, 0.100 * dist), local_geo["eye_angle"], 0.24),
        )
        brow_center = eye + local_geo["up"] * (0.145 * dist)
        protect = np.maximum(
            protect,
            _ellipse_mask((h, w), tuple(brow_center), (0.25 * dist, 0.060 * dist), local_geo["eye_angle"], 0.28),
        )
    protect = np.maximum(
        protect,
        _ellipse_mask(
            (h, w),
            tuple(local_geo["mouth_mid"]),
            (0.58 * local_geo["mouth_distance"], 0.30 * local_geo["mouth_distance"]),
            local_geo["mouth_angle"],
            0.24,
        ),
    )
    return np.clip(polygon * skin_color * (1.0 - np.clip(protect, 0.0, 1.0)), 0.0, 1.0).astype(np.float32)


def _warp_eye(
    image: np.ndarray,
    center: tuple[float, float],
    radii: tuple[float, float],
    angle: float,
    strength_x: float,
    strength_y: float | None = None,
) -> None:
    """在局部椭圆内做平滑径向形变：正强度放大，负强度缩小。

    水平和垂直方向使用不同强度：眼睛的上下开合变化比左右稍强，更接近
    人眼“睁大/眯起”的视觉变化，而不是简单把整块眼部等比例拉伸。
    """

    if strength_y is None:
        strength_y = strength_x
    if abs(strength_x) < 1e-5 and abs(strength_y) < 1e-5:
        return
    rx, ry = float(radii[0]), float(radii[1])
    cx, cy = float(center[0]), float(center[1])
    rad = np.deg2rad(angle)
    cos_a, sin_a = float(np.cos(rad)), float(np.sin(rad))
    extent_x = int(np.ceil(abs(cos_a) * rx + abs(sin_a) * ry)) + 2
    extent_y = int(np.ceil(abs(sin_a) * rx + abs(cos_a) * ry)) + 2
    height, width = image.shape[:2]
    x0, x1 = max(0, int(cx) - extent_x), min(width, int(cx) + extent_x + 1)
    y0, y1 = max(0, int(cy) - extent_y), min(height, int(cy) + extent_y + 1)
    if x1 <= x0 or y1 <= y0:
        return

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    u = (dx * cos_a + dy * sin_a) / max(rx, 1.0)
    v = (-dx * sin_a + dy * cos_a) / max(ry, 1.0)
    radius2 = u * u + v * v
    falloff = np.clip(1.0 - radius2, 0.0, 1.0) ** 2
    scale_x = 1.0 - strength_x * falloff
    scale_y = 1.0 - strength_y * falloff
    map_x = (cx + dx * scale_x).astype(np.float32)
    map_y = (cy + dy * scale_y).astype(np.float32)
    warped = cv2.remap(image, map_x, map_y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    image[y0:y1, x0:x1] = warped


def _nose_sculpt_delta(
    l_channel: np.ndarray,
    geo: dict[str, Any],
    skin: np.ndarray,
    value: int,
) -> tuple[np.ndarray, np.ndarray]:
    """受光自适应的鼻梁明暗塑形，返回 L 通道变化量与作用掩膜。

    参考鼻影/高光修容的通行原则：中央鼻梁提亮、两侧压暗，但必须保留
    原来的受光方向。直接固定“中间加亮、两侧减亮”会在侧光人脸上把
    本来受光的一侧也涂暗，导致不同人的鼻梁看起来方向相反。

    这里用局部低频亮度相对鼻区均值的偏差判断哪里本来就是高光、哪里
    本来就是阴影：
    * 正值只增强已有的亮脊与已有暗侧，不给受光侧强加阴影；
    * 负值压缩已有明暗差，让鼻梁显得更平，而不是把高光阴影对调。
    """

    if value == 0:
        return np.zeros_like(l_channel, dtype=np.float32), np.zeros_like(skin)
    shape = skin.shape
    dist = geo["eye_distance"]
    nose_vec = geo["nose_tip"] - geo["eye_mid"]
    nose_length = max(float(np.linalg.norm(nose_vec)), 1.0)
    along = nose_vec / nose_length
    perpendicular = np.asarray([-along[1], along[0]], np.float32)
    nose_angle = float(np.degrees(np.arctan2(nose_vec[1], nose_vec[0]))) - 90.0
    bridge_center = geo["eye_mid"] + nose_vec * 0.50
    side_vec = perpendicular * (0.17 * dist)

    bridge = _ellipse_mask(shape, tuple(bridge_center), (0.068 * dist, 0.44 * dist), nose_angle, 0.46)
    side_a = _ellipse_mask(
        shape, tuple(bridge_center - side_vec), (0.075 * dist, 0.38 * dist), nose_angle, 0.48
    )
    side_b = _ellipse_mask(
        shape, tuple(bridge_center + side_vec), (0.075 * dist, 0.38 * dist), nose_angle, 0.48
    )
    sides = np.maximum(side_a, side_b)
    union = np.clip(bridge + sides, 0.0, 1.0) * skin
    weight = float(union.sum())
    if weight < 1e-4:
        return np.zeros_like(l_channel, dtype=np.float32), union

    # 低频光照场：去掉皮肤微纹理，只判断自然的鼻梁高光与侧影分布。
    low = cv2.GaussianBlur(
        l_channel.astype(np.float32),
        (0, 0),
        sigmaX=max(1.2, 0.045 * dist),
        sigmaY=max(1.2, 0.045 * dist),
    )
    reference = float((low * union).sum() / weight)
    deviation = low - reference
    gain = value / 100.0
    if gain > 0:
        existing_highlight = np.clip(deviation, 0.0, None) * bridge * skin
        existing_shadow = np.clip(-deviation, 0.0, None) * sides * skin
        # 比旧版更克制：只顺着自然光增强，不制造发白的硬高光条。
        delta = gain * (0.65 * existing_highlight - 0.80 * existing_shadow)
    else:
        # 负值把局部明暗差向均值收拢，保持受光方向不变。
        delta = gain * deviation * union * 0.50
    return delta.astype(np.float32), union


def apply_beauty(
    image_bgr: np.ndarray,
    params: BeautyParams,
    faces: list[dict[str, Any]],
    face_params: Mapping[int, BeautyParams] | None = None,
) -> np.ndarray:
    """从原图一次性计算美颜效果；不修改传入数组。

    * ``face_params=None``：旧行为，所有脸共用同一组 ``params``；
    * 传入映射：可按人脸 ID 指定不同参数，未列出的脸保持原样；
      映射中参数全为 0 的人脸也不会被处理。
    """

    if not faces:
        return image_bgr.copy()

    if face_params is None:
        assignments = {int(face["id"]): params for face in faces}
    else:
        assignments = {int(face_id): p for face_id, p in face_params.items()}
    assignments = {face_id: p for face_id, p in assignments.items() if not p.is_identity}
    if not assignments:
        return image_bgr.copy()

    work = image_bgr.copy()
    height, width = work.shape[:2]

    # 1) 眼睛几何形变放在颜色处理前，后续所有细节都以形变后位置为参照。
    for face in faces:
        face_param = assignments.get(int(face["id"]))
        if face_param is None or face_param.eye_size == 0:
            continue
        geo = _geometry(face)
        dist = geo["eye_distance"]
        eye_gain = face_param.eye_size / 100.0
        for eye in (geo["right_eye"], geo["left_eye"]):
            _warp_eye(
                work,
                tuple(float(v) for v in eye),
                (max(0.25 * dist, 6.5), max(0.165 * dist, 4.5)),
                geo["eye_angle"],
                eye_gain * 0.60,
                eye_gain * 0.85,
            )

    for face in faces:
        face_param = assignments.get(int(face["id"]))
        if face_param is None:
            continue
        # 后续颜色/磨皮处理直接使用当前人脸的参数副本，多张脸互不串用。
        params = face_param
        smooth_gain = params.smooth / 100.0
        whiten_gain = params.whiten / 100.0
        roi = _face_roi(face, width, height)
        x1, y1, x2, y2 = roi
        if x2 - x1 < 8 or y2 - y1 < 8:
            continue
        geo = _roi_geometry(face, roi)
        dist = geo["eye_distance"]
        r_before = work[y1:y2, x1:x2].copy()
        skin = _skin_mask(r_before, geo, roi, face)
        shape = skin.shape

        # 2) 磨皮：双边保边滤波，只在皮肤区域按强度融合。完全不改 L/a/b 目标色。
        if params.smooth > 0:
            sigma_color = 24.0 + 1.10 * params.smooth
            sigma_space = 20.0 + 0.70 * params.smooth
            smoothed = cv2.bilateralFilter(
                r_before,
                d=21,
                sigmaColor=sigma_color,
                sigmaSpace=sigma_space,
                borderType=cv2.BORDER_REFLECT_101,
            )
            # 用略偏凹的响应让中低档也能看出来，同时保留自然边界。
            alpha = (min(1.0, smooth_gain ** 0.72) * 0.96) * skin
            work[y1:y2, x1:x2] = np.clip(
                smoothed.astype(np.float32) * alpha[..., None]
                + r_before.astype(np.float32) * (1.0 - alpha[..., None]),
                0,
                255,
            ).astype(np.uint8)

        if not any(
            (
                params.whiten,
                params.under_eye,
                params.cheek_tone,
                params.lashes,
                params.lip_color,
                params.nose_bridge,
            )
        ):
            continue

        r_base = work[y1:y2, x1:x2].copy()
        lab = cv2.cvtColor(r_base, cv2.COLOR_BGR2LAB).astype(np.float32)
        touched = np.zeros(shape, dtype=bool)

        def use(mask: np.ndarray, active: bool) -> np.ndarray:
            nonlocal touched
            if active:
                touched |= mask > 1e-4
            return mask

        # 3) 美白：仅调整人脸皮肤的 LAB 明度/黄度，带高光保护，不做任何模糊。
        if params.whiten > 0:
            l_now = lab[..., 0]
            delta_l = whiten_gain * (30.0 * (1.0 - l_now / 255.0) + 7.0)
            lab[..., 0] = np.clip(l_now + delta_l * skin, 0, 255)
            lab[..., 2] = np.clip(
                lab[..., 2] - whiten_gain * (3.5 + 3.0 * (1.0 - l_now / 255.0)) * skin,
                0,
                255,
            )
            use(skin, True)

        # 脸颊位置同时用于“脸颊色差”和下方鼻梁/眼周定位。
        cheek_left = geo["eye_mid"] + np.asarray([-0.62 * dist, 0.56 * dist], np.float32)
        cheek_right = geo["eye_mid"] + np.asarray([0.62 * dist, 0.56 * dist], np.float32)

        # 5) 脸颊色差：正值增加自然红润，负值减弱脸颊泛红/色差。
        if params.cheek_tone != 0:
            cheek_mask = np.maximum(
                _ellipse_mask(shape, tuple(cheek_left), (0.58 * dist, 0.40 * dist), geo["eye_angle"], 0.46),
                _ellipse_mask(shape, tuple(cheek_right), (0.58 * dist, 0.40 * dist), geo["eye_angle"], 0.46),
            ) * skin
            use(cheek_mask, True)
            tone = params.cheek_tone / 100.0
            if tone > 0:
                lab[..., 1] += cheek_mask * tone * 10.0
                lab[..., 2] += cheek_mask * tone * 2.0
                lab[..., 0] += cheek_mask * tone * 0.8
            else:
                lab[..., 1] += cheek_mask * tone * 7.0
                lab[..., 2] -= cheek_mask * tone * 0.8

        # 6) 眼下阴影：暗部多提亮、亮部少提亮，并对泛红略作中和。
        if params.under_eye > 0:
            under = np.zeros(shape, np.float32)
            for eye in (geo["right_eye"], geo["left_eye"]):
                center = eye + np.asarray([0.0, 0.205 * dist], np.float32)
                under = np.maximum(
                    under,
                    _ellipse_mask(shape, tuple(center), (0.29 * dist, 0.105 * dist), geo["eye_angle"], 0.38),
                )
            under *= skin
            use(under, True)
            gain = params.under_eye / 100.0
            l_now = lab[..., 0]
            lab[..., 0] += under * gain * (13.0 + 17.0 * (1.0 - l_now / 255.0))
            lab[..., 1] -= under * gain * 2.4

        # 7) 鼻梁立体度：用明暗塑形模拟“高度”，不承诺改变骨骼位置。
        if params.nose_bridge != 0:
            delta, nose_mask = _nose_sculpt_delta(lab[..., 0], geo, skin, params.nose_bridge)
            lab[..., 0] += delta
            use(nose_mask, True)

        # 8) 眼睑与睫毛：局部高频清晰度与对比度，让眼线/睫毛更清楚。
        if params.lashes > 0:
            eye_mask = np.zeros(shape, np.float32)
            for eye in (geo["right_eye"], geo["left_eye"]):
                center = eye + geo["up"] * (0.015 * dist)
                eye_mask = np.maximum(
                    eye_mask,
                    _ellipse_mask(shape, tuple(center), (0.235 * dist, 0.135 * dist), geo["eye_angle"], 0.26),
                )
            use(eye_mask, True)
            gain = params.lashes / 100.0
            l_now = lab[..., 0]
            high = l_now - cv2.GaussianBlur(l_now, (0, 0), sigmaX=1.15, sigmaY=1.15)
            local_contrast = l_now - cv2.GaussianBlur(l_now, (0, 0), sigmaX=3.0, sigmaY=3.0)
            lab[..., 0] += eye_mask * gain * (1.8 * high + 0.55 * local_contrast)

        # 9) 嘴唇颜色：按口角位置取椭圆，再用 a* 红色分量阈值排除皮肤与牙齿。
        if params.lip_color > 0:
            dm = geo["mouth_distance"]
            mouth_region = _ellipse_mask(
                shape,
                tuple(geo["mouth_mid"]),
                (0.61 * dm, 0.31 * dm),
                geo["mouth_angle"],
                0.24,
            )
            skin_a = lab[..., 1][skin > 0.45]
            baseline = float(np.median(skin_a)) if skin_a.size else 140.0
            redness = np.clip((lab[..., 1] - (baseline + 4.0)) / 12.0, 0.0, 1.0)
            lips = mouth_region * redness
            use(lips, True)
            gain = params.lip_color / 100.0
            lab[..., 1] += lips * gain * 12.0
            lab[..., 2] += lips * gain * 2.0
            lab[..., 0] += lips * gain * 3.5

        final_lab = np.clip(lab + 0.5, 0.0, 255.0).astype(np.uint8)
        final_roi = cv2.cvtColor(final_lab, cv2.COLOR_LAB2BGR)
        # 只有实际参数影响的像素才采用 LAB 往返结果，背景/未调区域保持逐像素不变。
        final_roi = np.where(touched[..., None], final_roi, r_base)
        work[y1:y2, x1:x2] = final_roi

    return work
