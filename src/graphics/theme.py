"""Editorial magazine visual theme, CJK font loader, and shared 16:9 drawing primitives."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Iterable, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont


# Bright Daylight Financial Magazine Editorial Palette (Economist / WSJ / Johnny Harris inspired)
PALETTE = {
    "paper_bg": (246, 242, 233),        # Warm alabaster paper
    "paper_grid": (232, 225, 211),      # Subtle drafting rule grid
    "card_bg": (255, 253, 248),         # Crisp warm card white
    "card_border": (219, 210, 194),     # Editorial card border
    "navy": (21, 34, 56),               # Deep authoritative editorial navy
    "navy_soft": (33, 50, 78),          # Secondary navy
    "ink": (28, 36, 49),                # Primary body ink
    "muted": (96, 107, 124),            # Secondary caption/date ink
    "gold": (217, 155, 38),             # Burnished amber-gold accent
    "gold_soft": (251, 240, 212),       # Pale amber wash
    "highlighter": (255, 224, 92),      # Translucent news highlighter yellow
    "red": (208, 66, 66),               # Risk / warning terracotta red
    "red_soft": (252, 233, 233),        # Pale warning wash
    "green": (27, 134, 88),             # Growth / optimistic emerald
    "green_soft": (227, 245, 236),      # Pale emerald wash
    "blue": (42, 108, 178),             # Analytical steel blue
    "blue_soft": (228, 240, 252),       # Pale steel wash
    "white": (255, 255, 255),
}

TONE_COLORS = {
    "gold": {"accent": PALETTE["gold"], "soft": PALETTE["gold_soft"], "text": (150, 96, 12)},
    "amber": {"accent": PALETTE["gold"], "soft": PALETTE["gold_soft"], "text": (150, 96, 12)},
    "red": {"accent": PALETTE["red"], "soft": PALETTE["red_soft"], "text": (166, 38, 38)},
    "green": {"accent": PALETTE["green"], "soft": PALETTE["green_soft"], "text": (18, 100, 64)},
    "blue": {"accent": PALETTE["blue"], "soft": PALETTE["blue_soft"], "text": (28, 82, 142)},
    "navy": {"accent": PALETTE["navy"], "soft": (231, 236, 244), "text": PALETTE["navy"]},
}

# Bottom subtitle safe zone: keep all programmatic graphics above y = 85.5% (y = 924 at 1080p)
SUBTITLE_SAFE_TOP_RATIO = 0.855

SERIF_FONT_CANDIDATES = (
    "C:/Windows/Fonts/NotoSerifTC-VF.ttf",
    "C:/Windows/Fonts/NotoSerifHK-VF.ttf",
    "C:/Windows/Fonts/msjhbd.ttc",
    "C:/Windows/Fonts/msjh.ttc",
)

SANS_BOLD_CANDIDATES = (
    "C:/Windows/Fonts/msjhbd.ttc",
    "C:/Windows/Fonts/NotoSansTC-VF.ttf",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/arialbd.ttf",
)

SANS_REGULAR_CANDIDATES = (
    "C:/Windows/Fonts/msjh.ttc",
    "C:/Windows/Fonts/NotoSansTC-VF.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/arial.ttf",
)


def _first_existing(paths: Iterable[str]) -> str | None:
    for path in paths:
        if Path(path).is_file():
            return path
    return None


@lru_cache(maxsize=128)
def load_font(style: str = "sans_bold", size: int = 32) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load crisp Traditional Chinese editorial font (serif_bold, serif, sans_bold, sans)."""
    size = max(12, int(size))
    if style in ("serif_bold", "serif"):
        font_path = _first_existing(SERIF_FONT_CANDIDATES)
        weight = 700 if style == "serif_bold" else 500
    elif style == "sans_bold":
        font_path = _first_existing(SANS_BOLD_CANDIDATES)
        weight = 700
    else:
        font_path = _first_existing(SANS_REGULAR_CANDIDATES)
        weight = 400

    if not font_path:
        return ImageFont.load_default()

    try:
        font = ImageFont.truetype(font_path, size)
        if font_path.lower().endswith("-vf.ttf") and hasattr(font, "set_variation_by_axes"):
            try:
                font.set_variation_by_axes([weight])
            except Exception:
                pass
        return font
    except Exception:
        return ImageFont.load_default()


def get_matplotlib_font_path() -> str | None:
    return _first_existing(SANS_BOLD_CANDIDATES) or _first_existing(SANS_REGULAR_CANDIDATES)


def ease_out_cubic(t: float) -> float:
    x = min(max(float(t), 0.0), 1.0)
    return 1.0 - (1.0 - x) ** 3


def ease_in_out_cubic(t: float) -> float:
    x = min(max(float(t), 0.0), 1.0)
    return 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2


def create_editorial_canvas(
    size: Tuple[int, int] = (1920, 1080),
    variant: str = "paper",
    kicker: str = "",
    chapter_label: str = "",
) -> Image.Image:
    """Create a 16:9 warm editorial paper or deep-navy backdrop with top magazine rule."""
    w, h = size
    if variant == "navy":
        img = Image.new("RGB", (w, h), PALETTE["navy"])
        draw = ImageDraw.Draw(img)
        # Subtle architectural grid
        step = max(48, w // 24)
        grid_color = (29, 46, 74)
        for x in range(step, w, step):
            draw.line([(x, 0), (x, h)], fill=grid_color, width=1)
        for y in range(step, h, step):
            draw.line([(0, y), (w, y)], fill=grid_color, width=1)
        # Top gold accent bar
        draw.rectangle([(0, 0), (w, 8)], fill=PALETTE["gold"])
        return img

    img = Image.new("RGB", (w, h), PALETTE["paper_bg"])
    draw = ImageDraw.Draw(img)

    # Subtle drafting paper grid
    step = max(48, w // 24)
    for x in range(step, w, step):
        draw.line([(x, 0), (x, h)], fill=PALETTE["paper_grid"], width=1)
    for y in range(step, h, step):
        draw.line([(0, y), (w, y)], fill=PALETTE["paper_grid"], width=1)

    # Top thin editorial header bar
    draw.rectangle([(0, 0), (w, 8)], fill=PALETTE["navy"])
    draw.rectangle([(0, 0), (int(w * 0.22), 8)], fill=PALETTE["gold"])

    margin_x = int(w * 0.055)
    header_y = int(h * 0.036)
    if kicker:
        kicker_font = load_font("sans_bold", max(18, int(h * 0.022)))
        draw.text((margin_x, header_y), kicker.upper(), font=kicker_font, fill=PALETTE["gold"])
    if chapter_label:
        ch_font = load_font("sans_bold", max(18, int(h * 0.020)))
        bbox = draw.textbbox((0, 0), chapter_label, font=ch_font)
        ch_w = bbox[2] - bbox[0]
        draw.text((w - margin_x - ch_w, header_y), chapter_label, font=ch_font, fill=PALETTE["muted"])

    if kicker or chapter_label:
        rule_y = int(h * 0.078)
        draw.line([(margin_x, rule_y), (w - margin_x, rule_y)], fill=PALETTE["card_border"], width=2)

    return img


def draw_shadow_card(
    base: Image.Image,
    rect: Tuple[int, int, int, int],
    radius: int = 20,
    fill: Tuple[int, int, int] = PALETTE["card_bg"],
    outline: Tuple[int, int, int] = PALETTE["card_border"],
    outline_width: int = 2,
    shadow_offset: Tuple[int, int] = (0, 10),
    shadow_blur: int = 18,
    shadow_alpha: int = 38,
) -> None:
    """Draw a rounded card with a soft diffused drop shadow onto an RGB or RGBA image in-place."""
    x0, y0, x1, y1 = [int(v) for v in rect]
    pad = shadow_blur * 2 + max(abs(shadow_offset[0]), abs(shadow_offset[1])) + 4
    w = (x1 - x0) + pad * 2
    h = (y1 - y0) + pad * 2

    shadow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow_layer)
    sx0 = pad + shadow_offset[0]
    sy0 = pad + shadow_offset[1]
    sdraw.rounded_rectangle(
        [sx0, sy0, sx0 + (x1 - x0), sy0 + (y1 - y0)],
        radius=radius,
        fill=(18, 28, 45, shadow_alpha),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_blur))

    paste_x = x0 - pad
    paste_y = y0 - pad
    base.paste(shadow_layer, (paste_x, paste_y), shadow_layer)

    draw = ImageDraw.Draw(base)
    draw.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=radius,
        fill=fill,
        outline=outline,
        width=outline_width,
    )


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
    max_lines: int | None = None,
) -> list[str]:
    """Wrap Traditional Chinese + English/number text cleanly within max_width pixels."""
    raw_paragraphs = str(text or "").splitlines()
    all_lines: list[str] = []

    for para in raw_paragraphs:
        cleaned = " ".join(para.split())
        if not cleaned:
            continue
        # Tokenize so English words / numbers stay intact while CJK chars can wrap naturally
        tokens: list[str] = []
        buf = ""
        for ch in cleaned:
            if ch.isascii() and (ch.isalnum() or ch in ".%$+-/,'"):
                buf += ch
            else:
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(ch)
        if buf:
            tokens.append(buf)

        current = ""
        for tok in tokens:
            if tok == " " and not current:
                continue
            candidate = current + tok
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if current and (bbox[2] - bbox[0]) > max_width:
                all_lines.append(current.strip())
                current = tok.lstrip()
            else:
                current = candidate
        if current.strip():
            all_lines.append(current.strip())

    if max_lines is not None and len(all_lines) > max_lines:
        trimmed = all_lines[:max_lines]
        if len(trimmed[-1]) > 2:
            trimmed[-1] = trimmed[-1][:-1] + "…"
        return trimmed
    return all_lines


def draw_badge(
    draw: ImageDraw.ImageDraw,
    pos: Tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    bg_color: Tuple[int, int, int],
    text_color: Tuple[int, int, int] = PALETTE["white"],
    pad_x: int = 18,
    pad_y: int = 8,
    radius: int = 999,
) -> Tuple[int, int]:
    """Draw a pill badge and return (width, height)."""
    x, y = pos
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    bw = tw + pad_x * 2
    bh = th + pad_y * 2
    r = min(radius, bh // 2)
    draw.rounded_rectangle([x, y, x + bw, y + bh], radius=r, fill=bg_color)
    draw.text((x + pad_x - bbox[0], y + pad_y - bbox[1]), text, font=font, fill=text_color)
    return bw, bh


def draw_callout_overlay(
    frame_size: Tuple[int, int],
    value: str,
    label: str | None = None,
    tone: str = "gold",
) -> Image.Image:
    """Build a crisp top-right frosted editorial stat card for 16:9 full-bleed images."""
    w, h = frame_size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cleaned_value = str(value or "").strip()
    if not cleaned_value:
        return overlay

    draw = ImageDraw.Draw(overlay)
    tone_style = TONE_COLORS.get((tone or "gold").lower(), TONE_COLORS["gold"])
    accent = (*tone_style["accent"], 255)

    val_font = load_font("sans_bold", max(28, int(h * 0.044)))
    val_bbox = draw.textbbox((0, 0), cleaned_value, font=val_font)
    val_w, val_h = val_bbox[2] - val_bbox[0], val_bbox[3] - val_bbox[1]

    cleaned_label = str(label or "").strip()
    lbl_font = load_font("sans_bold", max(18, int(h * 0.023)))
    lbl_w = lbl_h = lbl_gap = 0
    lbl_bbox = None
    if cleaned_label:
        lbl_bbox = draw.textbbox((0, 0), cleaned_label, font=lbl_font)
        lbl_w, lbl_h = lbl_bbox[2] - lbl_bbox[0], lbl_bbox[3] - lbl_bbox[1]
        lbl_gap = 10

    accent_w = 10
    pad_x = 28
    pad_y = 22
    content_w = max(val_w, lbl_w)
    card_w = min(int(w * 0.44), pad_x + accent_w + 20 + content_w + pad_x)
    card_h = pad_y * 2 + val_h + lbl_gap + lbl_h

    margin_x = int(w * 0.045)
    margin_y = int(h * 0.055)
    x0 = w - margin_x - card_w
    y0 = margin_y

    draw.rounded_rectangle(
        [x0, y0, x0 + card_w, y0 + card_h],
        radius=18,
        fill=(16, 24, 40, 218),
        outline=(255, 255, 255, 58),
        width=2,
    )
    draw.rounded_rectangle(
        [x0 + pad_x, y0 + 18, x0 + pad_x + accent_w, y0 + card_h - 18],
        radius=5,
        fill=accent,
    )

    tx = x0 + pad_x + accent_w + 20
    ty = y0 + pad_y
    if cleaned_label and lbl_bbox is not None:
        draw.text((tx - lbl_bbox[0], ty - lbl_bbox[1]), cleaned_label, font=lbl_font, fill=(215, 224, 236, 255))
        ty += lbl_h + lbl_gap

    value_tint = {
        "gold": (255, 213, 79, 255),
        "amber": (255, 213, 79, 255),
        "red": (255, 128, 128, 255),
        "green": (114, 240, 172, 255),
        "blue": (140, 203, 255, 255),
    }.get((tone or "gold").lower(), (255, 213, 79, 255))

    draw.text((tx - val_bbox[0], ty - val_bbox[1]), cleaned_value, font=val_font, fill=value_tint)
    return overlay
