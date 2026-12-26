from __future__ import annotations

import hashlib
from dataclasses import replace

import cv2
import numpy as np
import pytest
from PIL import Image

from services.watermark import DEFAULT_BRAND, WatermarkOptions, _metadata_lines, render_footer


def post_watermark(client, raw: bytes, **fields):
    data = {
        "brand_text": fields.pop("brand_text", DEFAULT_BRAND),
        "opacity": str(fields.pop("opacity", 90)),
        "show_date": str(fields.pop("show_date", False)).lower(),
        "date": fields.pop("date", ""),
        "show_capture": str(fields.pop("show_capture", False)).lower(),
        "captured_at": fields.pop("captured_at", ""),
        "location": fields.pop("location", ""),
        **{key: str(value) for key, value in fields.items()},
    }
    return client.post(
        "/api/watermark",
        files={"file": ("portrait.png", raw, "image/png")},
        data=data,
    )


def decode(response) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
    assert image is not None
    return image


def test_watermark_is_lossless_png_and_only_changes_bottom_region(client, portrait_bytes, portrait_bgr):
    response = post_watermark(client, portrait_bytes)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    out = decode(response)
    assert out.shape == portrait_bgr.shape
    # 上半部分 60% 一个像素都不能变；水印只出现在底部文字所在区域。
    assert np.array_equal(out[: int(out.shape[0] * 0.6)], portrait_bgr[: int(out.shape[0] * 0.6)])
    changed = np.any(out != portrait_bgr, axis=2)
    bottom = changed[int(out.shape[0] * 0.75):]
    assert bottom.sum() > 500
    # 只有文字字形：默认主水印在左下角，底栏右半侧没有被整片染色或压暗。
    right_bottom = slice(int(out.shape[0] * 0.65), None), slice(out.shape[1] // 2, None)
    assert np.array_equal(out[right_bottom], portrait_bgr[right_bottom])
    # 文字只占底部区域很小一部分，而不是覆盖整条底栏的矩形阴影。
    bottom_region = out[int(out.shape[0] * 0.7):, :]
    changed_fraction = np.any(bottom_region != portrait_bgr[int(out.shape[0] * 0.7):, :], axis=2).mean()
    assert changed_fraction < 0.08


def test_default_brand_is_exactly_xingtu_gongfang(portrait_bgr):
    from services.watermark import WatermarkOptions, render_footer

    assert DEFAULT_BRAND == "醒图工坊"
    assert WatermarkOptions().brand_text == "醒图工坊"
    image = Image.fromarray(cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2RGB))
    rendered = render_footer(image, WatermarkOptions())
    assert rendered.size == image.size


def test_date_and_capture_location_are_optional_and_independent(client, portrait_bytes):
    plain = post_watermark(client, portrait_bytes)
    with_date = post_watermark(client, portrait_bytes, show_date=True, date="2026-12-20")
    with_capture = post_watermark(
        client, portrait_bytes, show_capture=True, captured_at="2025-06-01T10:30", location="杭州 · 西湖"
    )
    with_both = post_watermark(
        client, portrait_bytes, show_date=True, date="2026-12-20", show_capture=True,
        captured_at="2025-06-01T10:30", location="杭州 · 西湖",
    )
    assert all(response.status_code == 200 for response in (plain, with_date, with_capture, with_both))
    contents = [response.content for response in (plain, with_date, with_capture, with_both)]
    assert len(set(contents)) == 4

    # 只改变元数据，不应改动主标题所在的底栏上部；差异限定在主行下方的小字区。
    plain_pixels = decode(plain)
    date_pixels = decode(with_date)
    diff_rows = np.where(np.any(plain_pixels != date_pixels, axis=2))[0]
    assert len(diff_rows) > 0
    assert min(diff_rows) > plain_pixels.shape[0] * 0.83


def test_metadata_line_order_title_above_small_details():
    lines = _metadata_lines(
        WatermarkOptions(show_date=True, date="2026-12-20", show_capture=True, captured_at="2025-06-01T10:30", location="杭州")
    )
    assert lines[0] == "生成日期  ·  2026.12.20"
    assert lines[1] == "拍摄信息  ·  2025-06-01 10:30  ·  杭州"
    # 只打开开关但不填写拍摄信息时，不生成空行。
    assert _metadata_lines(WatermarkOptions(show_capture=True)) == []
    assert _metadata_lines(WatermarkOptions()) == []


def test_brand_and_opacity_are_editable_and_render_deterministically(client, portrait_bytes):
    a = post_watermark(client, portrait_bytes, brand_text="醒图工坊 @小星", opacity=88)
    b = post_watermark(client, portrait_bytes, brand_text="醒图工坊 @小星", opacity=88)
    c = post_watermark(client, portrait_bytes, brand_text="醒图工坊 @另一个名字", opacity=88)
    low = post_watermark(client, portrait_bytes, brand_text="醒图工坊 @小星", opacity=30)
    assert a.status_code == 200
    assert a.content == b.content
    assert hashlib.sha256(a.content).hexdigest() == hashlib.sha256(b.content).hexdigest()
    assert a.content != c.content
    assert a.content != low.content
    # 纯文字的不透明度越低，字形像素相对原图的改动幅度越小。
    original_pixels = cv2.imdecode(np.frombuffer(portrait_bytes, np.uint8), cv2.IMREAD_COLOR).astype(float)
    strong_delta = np.abs(decode(a).astype(float) - original_pixels).sum()
    pale_delta = np.abs(decode(low).astype(float) - original_pixels).sum()
    assert 0 < pale_delta < strong_delta


def test_optional_metadata_uses_main_ink_and_follows_opacity(triptych_bgr):
    from services.watermark import _DARK_INK, _LIGHT_INK, WatermarkOptions, render_footer

    base = Image.fromarray(cv2.cvtColor(triptych_bgr, cv2.COLOR_BGR2RGB))
    base_pixels = np.asarray(base).astype(np.int32)
    fields = dict(
        show_date=True,
        date="2026-12-20",
        show_capture=True,
        captured_at="2025-06-01T10:30",
        location="杭州 · 西湖",
    )
    strong = np.asarray(render_footer(base, WatermarkOptions(opacity=100, **fields))).astype(np.int32)
    changed = np.any(strong != base_pixels, axis=2)

    # 这幅样张的主水印落在橙色衣服上，主文字选择暖白字色。
    changed_rows = np.where(changed.any(axis=1))[0]
    gaps = np.where(np.diff(changed_rows) > 1)[0]
    assert len(gaps) >= 1
    # 主标题是第一个连续文字区，之后全部是日期与拍摄信息小字。
    metadata_rows = changed_rows[gaps[0] + 1 :]
    metadata_mask = np.zeros(changed.shape, dtype=bool)
    metadata_mask[metadata_rows] = True
    metadata_pixels = strong[metadata_mask]
    full_alpha_core = np.all(metadata_pixels == np.array(_LIGHT_INK, dtype=np.int32), axis=1)
    assert int(full_alpha_core.sum()) >= 20
    # 可选小字不再单独选择深棕墨色，而是与主水印共用暖白。
    assert not np.any(np.all(metadata_pixels == np.array(_DARK_INK, dtype=np.int32), axis=1))

    # 小字的核心字形像素按与主文字相同的 alpha 与底图合成，随不透明度同步变淡。
    for opacity in (30, 60, 80):
        rendered = np.asarray(render_footer(base, WatermarkOptions(opacity=opacity, **fields))).astype(np.int32)
        alpha = int(round(255 * opacity / 100.0))
        expected = (
            base_pixels[metadata_mask][full_alpha_core] * (255 - alpha)
            + np.array(_LIGHT_INK, dtype=np.int32) * alpha
            + 127
        ) // 255
        assert np.array_equal(rendered[metadata_mask][full_alpha_core], expected)


def test_watermark_service_handles_cjk_fonts_and_long_text_without_crashing(portrait_bgr):
    image = Image.fromarray(cv2.cvtColor(portrait_bgr, cv2.COLOR_BGR2RGB))
    options = WatermarkOptions(
        brand_text="醒图工坊 @" + "很长的用户名" * 6,
        opacity=80,
        show_date=True,
        date="2026-12-20",
        show_capture=True,
        captured_at="2025-06-01T10:30",
        location="一个很长很长的拍摄地点" * 3,
    )
    rendered = render_footer(image, options)
    assert rendered.size == image.size
    assert not np.array_equal(np.asarray(rendered), np.asarray(image))


@pytest.mark.parametrize(
    "field,value",
    [("opacity", 29), ("opacity", 101), ("brand_text", "   "), ("brand_text", "名" * 49), ("location", "地" * 33)],
)
def test_watermark_endpoint_rejects_invalid_fields(client, portrait_bytes, field, value):
    response = post_watermark(client, portrait_bytes, **{field: value})
    assert response.status_code == 422


def test_watermark_rejects_invalid_image(client):
    response = post_watermark(client, b"not-an-image")
    assert response.status_code == 400


def test_watermark_options_whitespace_is_sanitized_for_one_line_caption():
    lines = _metadata_lines(
        WatermarkOptions(show_capture=True, captured_at="2025-06-01T10:30\n恶意换行", location="杭州\t西湖")
    )
    assert len(lines) == 1
    assert "\n" not in lines[0] and "\t" not in lines[0]
