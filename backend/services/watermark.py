"""纯文字水印：默认“醒图工坊” + 可选的小字日期/拍摄信息。

不绘制整片底栏、渐隐带、色块或文字阴影，只把文字字形叠加到原图上。
为了让纯文字在明暗不同的照片上都可读，会根据文字背后区域的亮度自动选择
暖白或深棕字色。位置固定在底部，不做任意拖动。
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DEFAULT_BRAND = "醒图工坊"
WM_LIMITS = {
    "opacity": (30, 100),
    "brand_text": (1, 48),
    "date": (0, 24),
    "captured_at": (0, 32),
    "location": (0, 32),
}


@dataclass(frozen=True)
class WatermarkOptions:
    brand_text: str = DEFAULT_BRAND
    opacity: int = 90
    show_date: bool = False
    date: str = ""
    show_capture: bool = False
    captured_at: str = ""
    location: str = ""

    def __post_init__(self) -> None:
        low, high = WM_LIMITS["opacity"]
        if isinstance(self.opacity, bool) or not isinstance(self.opacity, (int, np.integer)):
            raise ValueError("opacity 必须是整数")
        if not low <= int(self.opacity) <= high:
            raise ValueError(f"opacity 超出范围 [{low}, {high}]")
        if not 1 <= len(self.brand_text.strip()) <= WM_LIMITS["brand_text"][1]:
            raise ValueError("水印内容不能为空，且不超过 48 个字符")


def _one_line(value: str, limit: int = 48) -> str:
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").replace("\t", " ").split())[:limit]


_REGULAR_FONTS = (
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
)
_BOLD_FONTS = (
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    *(_REGULAR_FONTS[2:]),
)


def _font_candidates() -> tuple[str, ...]:
    here = Path(__file__).resolve().parent.parent / "fonts"
    bundled = tuple(str(p) for p in sorted(here.glob("*")) if p.suffix.lower() in {".ttf", ".ttc", ".otf"})
    return bundled + _REGULAR_FONTS


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = ((*_BOLD_FONTS, *_font_candidates()) if bold else _font_candidates())
    for font_path in candidates:
        try:
            return ImageFont.truetype(str(font_path), size)
        except OSError:
            continue
    for font_path in _REGULAR_FONTS:
        try:
            return ImageFont.truetype(font_path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _ellipsize(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: float) -> str:
    if draw.textlength(text, font=font) <= max_width:
        return text
    cut = text
    while cut and draw.textlength(cut + "…", font=font) > max_width:
        cut = cut[:-1]
    return (cut + "…") if cut else ""


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    desired_size: int,
    max_width: float,
    bold: bool = False,
    minimum: int = 8,
) -> tuple[ImageFont.ImageFont, str]:
    size = max(minimum, int(desired_size))
    while size >= minimum:
        font = load_font(size, bold)
        if draw.textlength(text, font=font) <= max_width:
            return font, text
        size -= 1
    font = load_font(minimum, bold)
    return font, _ellipsize(draw, text, font, max_width)


def _metadata_lines(options: WatermarkOptions) -> list[str]:
    lines: list[str] = []
    if options.show_date:
        date_text = _one_line(options.date.replace("-", ".").replace("/", "."), 24)
        if date_text:
            lines.append(f"生成日期  ·  {date_text}")
    if options.show_capture:
        stamp = _one_line(options.captured_at.replace("T", " "), 32)
        place = _one_line(options.location, 32)
        parts = [part for part in (stamp, place) if part]
        if parts:
            lines.append("拍摄信息  ·  " + "  ·  ".join(parts))
    return lines


_LIGHT_INK = (255, 249, 234)
_DARK_INK = (26, 17, 8)


def _relative_luminance(rgb: np.ndarray) -> np.ndarray:
    """把 0–255 的 sRGB 转为 WCAG 相对亮度，用于自动选可读的纯文字颜色。"""
    normalized = np.clip(rgb.astype(np.float32) / 255.0, 0.0, 1.0)
    linear = np.where(normalized <= 0.04045, normalized / 12.92, ((normalized + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[..., 0] + 0.7152 * linear[..., 1] + 0.0722 * linear[..., 2]


def _contrast_ratio(luminance: np.ndarray, ink: tuple[int, int, int]) -> np.ndarray:
    ink_luminance = float(_relative_luminance(np.asarray(ink, np.float32)))
    lighter = np.maximum(luminance, ink_luminance)
    darker = np.minimum(luminance, ink_luminance)
    return (lighter + 0.05) / (darker + 0.05)


def _readable_ink(base_rgb: Image.Image, box: tuple[int, int, int, int]) -> tuple[int, int, int]:
    """根据文字背后区域的背景，选择暖白或深棕；不添加描边、阴影或底色。"""
    x0, y0, x1, y1 = box
    width, height = base_rgb.size
    x0, x1 = max(0, min(width, x0)), max(0, min(width, x1))
    y0, y1 = max(0, min(height, y0)), max(0, min(height, y1))
    if x1 <= x0 or y1 <= y0:
        return _LIGHT_INK
    region = np.asarray(base_rgb.convert("RGB"))[y0:y1, x0:x1]
    background = _relative_luminance(region).mean()
    light_score = float(_contrast_ratio(np.asarray(background), _LIGHT_INK))
    dark_score = float(_contrast_ratio(np.asarray(background), _DARK_INK))
    return _DARK_INK if dark_score >= light_score else _LIGHT_INK


def render_footer(base_rgb: Image.Image, options: WatermarkOptions) -> Image.Image:
    """只在底部叠加文字字形；不绘制底栏、渐隐带、阴影或装饰条。"""

    width, height = base_rgb.size
    base_rgb = base_rgb.convert("RGB")
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    opacity = options.opacity / 100.0
    brand = _one_line(options.brand_text, 48) or DEFAULT_BRAND
    lines = _metadata_lines(options)

    pad_x = max(18, round(width * 0.038))
    bottom_margin = max(14, round(min(width, height) * 0.036))
    main_size = int(np.clip(round(min(width * 0.039, height * 0.078)), 18, 62))
    meta_size = max(10, round(main_size * 0.48))
    max_text_width = width - 2 * pad_x
    main_font, brand = _fit_font(draw, brand, main_size, max_text_width, bold=True, minimum=14)
    main_box = draw.textbbox((0, 0), brand, font=main_font)
    main_h = main_box[3] - main_box[1]
    meta_gap = max(4, round(main_size * 0.30))
    meta_line_h = round(meta_size * 1.45)
    meta_block = (meta_gap + len(lines) * meta_line_h) if lines else 0
    block_h = main_h + meta_block
    main_top = max(0, height - bottom_margin - block_h)
    text_x = pad_x
    main_y = main_top - main_box[1]
    main_ink = _readable_ink(
        base_rgb,
        (text_x, main_top, text_x + int(draw.textlength(brand, font=main_font)) + 1, main_top + main_h + 1),
    )
    draw.text((text_x, main_y), brand, font=main_font, fill=(*main_ink, int(round(255 * opacity))))

    if lines:
        y = main_top + main_h + meta_gap
        for line in lines:
            font, fitted = _fit_font(draw, line, meta_size, max_text_width, bold=False, minimum=8)
            box = draw.textbbox((0, 0), fitted, font=font)
            line_h = box[3] - box[1]
            draw_y = y + max(0, (meta_line_h - line_h) // 2) - box[1]
            line_width = int(draw.textlength(fitted, font=font)) + 1
            ink = _readable_ink(base_rgb, (text_x, y, text_x + line_width, y + meta_line_h))
            draw.text((text_x, draw_y), fitted, font=font, fill=(*ink, int(round(255 * opacity))))
            y += meta_line_h

    return Image.alpha_composite(base_rgb.convert("RGBA"), overlay).convert("RGB")


def watermark_bytes(image_bytes: bytes, options: WatermarkOptions) -> bytes:
    """解码任意 Pillow 支持的图片并返回无损 PNG；不写回输入文件。"""

    with Image.open(io.BytesIO(image_bytes)) as opened:
        base = opened.convert("RGB")
    result = render_footer(base, options)
    out = io.BytesIO()
    result.save(out, format="PNG")
    return out.getvalue()
