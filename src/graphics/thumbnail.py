"""1280x720 High-CTR YouTube Thumbnail Generator for 16:9 long-form documentaries."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from src.graphics.theme import PALETTE, load_font


THUMBNAIL_SIZE = (1280, 720)
DEFAULT_CHANNEL_TAG = "矽谷看台股"


def _fit_cover_crop(img: Image.Image, target_w: int, target_h: int, focus_y: float = 0.45, focus_x: float = 0.5) -> Image.Image:
    """Resize and crop image to cover (target_w, target_h) anchored around (focus_x, focus_y)."""
    src = img.convert("RGB")
    sw, sh = src.size
    scale = max(target_w / sw, target_h / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)

    max_x = max(0, nw - target_w)
    max_y = max(0, nh - target_h)
    left = int(round(max_x * min(1.0, max(0.0, focus_x))))
    top = int(round(max_y * min(1.0, max(0.0, focus_y))))
    return resized.crop((left, top, left + target_w, top + target_h))


def _fit_font_to_width(text: str, style: str, max_px: int, start_size: int, min_size: int = 56):
    """Shrink font size cleanly until text fits max_px width."""
    dummy = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    size = start_size
    while size >= min_size:
        font = load_font(style, size)
        bbox = dummy.textbbox((0, 0), text, font=font, stroke_width=max(4, size // 18))
        if (bbox[2] - bbox[0]) <= max_px:
            return font, size
        size -= 6
    return load_font(style, min_size), min_size


def _draw_stroked_text(
    base: Image.Image,
    pos: Tuple[int, int],
    text: str,
    font,
    fill: Tuple[int, int, int],
    stroke_fill: Tuple[int, int, int] = (10, 14, 22),
    stroke_width: int = 12,
    shadow_offset: Tuple[int, int] = (0, 14),
) -> Tuple[int, int, int, int]:
    """Draw crisp bold text with soft drop shadow and thick outer stroke for mobile legibility."""
    x, y = pos
    # Soft drop shadow layer
    shadow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow_layer)
    sdraw.text(
        (x + shadow_offset[0], y + shadow_offset[1]),
        text,
        font=font,
        fill=(0, 0, 0, 185),
        stroke_width=stroke_width + 4,
        stroke_fill=(0, 0, 0, 185),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=12))
    base.alpha_composite(shadow_layer)

    draw = ImageDraw.Draw(base)
    draw.text(
        (x, y),
        text,
        font=font,
        fill=fill + (255,),
        stroke_width=stroke_width,
        stroke_fill=stroke_fill + (255,),
    )
    bbox = draw.textbbox((x, y), text, font=font, stroke_width=stroke_width)
    return bbox


def _apply_left_scrim(canvas: Image.Image, accent: str = "red", solid_until: float = 0.42, fade_until: float = 0.78) -> Image.Image:
    """Blend a rich dark editorial gradient scrim on the left half for ultra-high text contrast."""
    w, h = canvas.size
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)
    alpha_1d = np.clip((fade_until - xs) / max(0.01, (fade_until - solid_until)), 0.0, 1.0)
    # Smoothstep curve for natural magazine blend
    alpha_1d = alpha_1d * alpha_1d * (3.0 - 2.0 * alpha_1d)
    alpha_2d = np.broadcast_to(alpha_1d[None, :], (h, w))

    # Deep navy-charcoal scrim with subtle radial warmth
    scrim = np.zeros((h, w, 4), dtype=np.uint8)
    scrim[:, :, 0] = 14
    scrim[:, :, 1] = 22
    scrim[:, :, 2] = 38
    scrim[:, :, 3] = np.clip(alpha_2d * 246.0, 0, 255).astype(np.uint8)

    out = canvas.convert("RGBA")
    out.alpha_composite(Image.fromarray(scrim, mode="RGBA"))

    # Subtle accent spotlight glow at upper-left/mid-left
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    glow_rgb = (212, 52, 52) if accent == "red" else (225, 162, 34)
    gdraw.ellipse([-260, -180, int(w * 0.56), int(h * 0.72)], fill=glow_rgb + (58,))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=140))
    out.alpha_composite(glow)
    return out


def _compose_portrait_drama(image_path: Path, size: Tuple[int, int], focus_y: float = 0.42, accent: str = "red") -> Image.Image:
    """Dramatic dark-left / large-portrait-right YouTube thumbnail composition."""
    w, h = size
    base = Image.new("RGBA", (w, h), (15, 24, 42, 255))

    # Subtle drafting grid on left dark canvas
    gdraw = ImageDraw.Draw(base)
    for gx in range(0, int(w * 0.65), 96):
        gdraw.line([(gx, 0), (gx, h)], fill=(25, 39, 64, 255), width=2)
    for gy in range(0, h, 96):
        gdraw.line([(0, gy), (int(w * 0.65), gy)], fill=(25, 39, 64, 255), width=2)

    # Dramatic backlit crisis aura behind portrait on right
    aura = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    adraw = ImageDraw.Draw(aura)
    aura_rgb = (215, 52, 52) if accent == "red" else (232, 165, 38)
    adraw.ellipse([int(w * 0.42), int(h * 0.04), int(w * 1.06), int(h * 0.98)], fill=aura_rgb + (105,))
    aura = aura.filter(ImageFilter.GaussianBlur(radius=110))
    base.alpha_composite(aura)

    # Place cropped portrait on right 58% of frame with feathered left edge
    right_w = int(w * 0.62)
    with Image.open(image_path) as raw:
        portrait = _fit_cover_crop(raw, right_w, h, focus_y=focus_y, focus_x=0.52)
        portrait = ImageEnhance.Contrast(portrait).enhance(1.12)
        portrait = ImageEnhance.Color(portrait).enhance(1.06)

    xs = np.linspace(0.0, 1.0, right_w, dtype=np.float32)
    # Feather left 30% of portrait smoothly into the dark navy background
    mask_1d = np.clip(xs / 0.30, 0.0, 1.0)
    mask_1d = mask_1d * mask_1d * (3.0 - 2.0 * mask_1d)
    mask_2d = np.broadcast_to((mask_1d * 255.0).astype(np.uint8)[None, :], (h, right_w))
    portrait_rgba = portrait.convert("RGBA")
    portrait_rgba.putalpha(Image.fromarray(mask_2d, mode="L"))
    base.alpha_composite(portrait_rgba, dest=(w - right_w, 0))

    # Subtle bottom dark gradient to ground text & keep framing crisp
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)
    b_alpha = np.clip((ys - 0.72) / 0.28, 0.0, 1.0) * 125.0
    b_grad = np.zeros((h, w, 4), dtype=np.uint8)
    b_grad[:, :, 0] = 10
    b_grad[:, :, 1] = 16
    b_grad[:, :, 2] = 28
    b_grad[:, :, 3] = np.broadcast_to(b_alpha.astype(np.uint8)[:, None], (h, w))
    base.alpha_composite(Image.fromarray(b_grad, mode="RGBA"))
    return base


def _compose_hero_split(image_path: Path, size: Tuple[int, int], focus_x: float = 0.58, focus_y: float = 0.45, accent: str = "gold") -> Image.Image:
    """Full-bleed 16:9 hero illustration with rich left dark scrim so right visual shines."""
    w, h = size
    with Image.open(image_path) as raw:
        bg = _fit_cover_crop(raw, w, h, focus_y=focus_y, focus_x=focus_x)
        bg = ImageEnhance.Contrast(bg).enhance(1.14)
        bg = ImageEnhance.Color(bg).enhance(1.10)
    return _apply_left_scrim(bg, accent=accent, solid_until=0.36, fade_until=0.72)


def infer_default_thumbnail_spec(script: Dict[str, Any]) -> Dict[str, Any]:
    """Derive a clean thumbnail spec automatically when metadata.json omits one."""
    title = str(script.get("title") or "深度財經解析").strip()
    fmt = str(script.get("format") or "").strip().lower()
    segments = script.get("segments") or []

    chosen_image = None
    layout = "hero_split"
    if fmt != "what_if_scenario":
        for seg in segments:
            vis = seg.get("visual") or {}
            if vis.get("type") == "portrait_split" and vis.get("image"):
                chosen_image = vis["image"]
                layout = "portrait_drama"
                break
    if not chosen_image:
        for seg in segments:
            vis = seg.get("visual") or {}
            if vis.get("image"):
                chosen_image = vis["image"]
                layout = "hero_split"
                break

    # Split title into two crisp punchy lines
    clean = title.replace("！", " ").replace("？", "? ").replace("＋", " ")
    mid = max(4, min(8, len(clean) // 2))
    top_line = clean[:mid].strip()
    bottom_line = clean[mid : mid + 8].strip() or "關鍵真相"

    return {
        "layout": layout,
        "image": chosen_image,
        "badge": "深度沙盤推演" if fmt == "what_if_scenario" else "深度風暴拆解",
        "headline_top": top_line,
        "headline_bottom": bottom_line,
        "sub_pill": "6分鐘看懂真實數據與利益鏈",
        "accent": "gold" if fmt == "what_if_scenario" else "red",
        "channel_tag": DEFAULT_CHANNEL_TAG,
    }


def render_youtube_thumbnail(
    spec: Dict[str, Any],
    image_path: Path | None,
    output_path: str | Path,
) -> Path:
    """Render a crisp 1280x720 (<2MB JPEG) high-CTR YouTube thumbnail (2x supersampled)."""
    # 2x supersample (2560x1440 -> 1280x720) for razor-sharp typography & badges
    W, H = THUMBNAIL_SIZE[0] * 2, THUMBNAIL_SIZE[1] * 2
    layout = str(spec.get("layout") or "hero_split").strip().lower()
    accent = str(spec.get("accent") or "red").strip().lower()
    focus_y = float(spec.get("crop_y_ratio", 0.42))
    focus_x = float(spec.get("crop_x_ratio", 0.56))

    if image_path is not None and image_path.is_file():
        if layout == "portrait_drama":
            canvas = _compose_portrait_drama(image_path, (W, H), focus_y=focus_y, accent=accent)
        else:
            canvas = _compose_hero_split(image_path, (W, H), focus_x=focus_x, focus_y=focus_y, accent=accent)
    else:
        canvas = Image.new("RGBA", (W, H), PALETTE["navy"] + (255,))
        canvas = _apply_left_scrim(canvas, accent=accent)

    draw = ImageDraw.Draw(canvas)

    # Top editorial accent hairline across full frame
    top_bar_color = PALETTE["red"] if accent == "red" else PALETTE["gold"]
    draw.rectangle([0, 0, W, 16], fill=top_bar_color + (255,))

    margin_x = 112
    text_max_w = int(W * 0.56)  # Keep all text cleanly on left 56% (zero overlap with subject or bottom-right duration pill)

    # 1. Subtle brand corner stamp (top-left)
    channel_tag = str(spec.get("channel_tag") or DEFAULT_CHANNEL_TAG).strip()
    if channel_tag:
        f_brand = load_font("sans_bold", 48)
        b_box = draw.textbbox((0, 0), channel_tag, font=f_brand)
        bw = b_box[2] - b_box[0]
        bh = b_box[3] - b_box[1]
        bx0, by0 = margin_x, 86
        draw.rounded_rectangle(
            [bx0, by0, bx0 + bw + 56, by0 + bh + 30],
            radius=16,
            fill=(16, 26, 44, 215),
            outline=PALETTE["gold"] + (235,),
            width=4,
        )
        draw.text((bx0 + 28, by0 + 11 - b_box[1]), channel_tag, font=f_brand, fill=PALETTE["gold"] + (255,))

    # 2. High-contrast alert badge ribbon
    badge_text = str(spec.get("badge") or "").strip()
    next_y = 228
    if badge_text:
        f_badge, _ = _fit_font_to_width(badge_text, "sans_bold", text_max_w - 80, start_size=76, min_size=48)
        bb = draw.textbbox((0, 0), badge_text, font=f_badge)
        bw = bb[2] - bb[0]
        bh = bb[3] - bb[1]
        pill_fill = (208, 44, 44, 250) if accent == "red" else (246, 186, 36, 252)
        pill_text = (255, 255, 255, 255) if accent == "red" else (18, 24, 36, 255)
        px0, py0 = margin_x, next_y
        draw.rounded_rectangle([px0, py0, px0 + bw + 76, py0 + bh + 44], radius=22, fill=pill_fill)
        draw.text((px0 + 38, py0 + 20 - bb[1]), badge_text, font=f_badge, fill=pill_text)
        next_y = py0 + bh + 86

    # 3. MASSIVE 2-line impact headline (ultra-readable even on tiny smartphone cards)
    line1 = str(spec.get("headline_top") or "").strip()
    line2 = str(spec.get("headline_bottom") or "").strip()

    if line1:
        f1, s1 = _fit_font_to_width(line1, "sans_bold", text_max_w, start_size=248, min_size=130)
        b1 = _draw_stroked_text(
            canvas,
            (margin_x, next_y),
            line1,
            f1,
            fill=(255, 255, 255),
            stroke_width=max(10, s1 // 15),
        )
        next_y = b1[3] + 24

    if line2:
        f2, s2 = _fit_font_to_width(line2, "sans_bold", text_max_w, start_size=262, min_size=136)
        line2_fill = (255, 214, 68) if accent == "red" else (255, 107, 88)
        if spec.get("headline_bottom_color") == "gold":
            line2_fill = (255, 214, 68)
        elif spec.get("headline_bottom_color") == "red":
            line2_fill = (255, 92, 82)
        b2 = _draw_stroked_text(
            canvas,
            (margin_x, next_y),
            line2,
            f2,
            fill=line2_fill,
            stroke_width=max(11, s2 // 14),
        )
        next_y = b2[3] + 54

    # 4. Punchy bottom takeaway pill (strictly left-aligned, well away from bottom-right duration badge)
    sub_pill = str(spec.get("sub_pill") or "").strip()
    if sub_pill:
        f_sub, _ = _fit_font_to_width(sub_pill, "sans_bold", text_max_w - 60, start_size=74, min_size=46)
        sb = draw.textbbox((0, 0), sub_pill, font=f_sub)
        sw = sb[2] - sb[0]
        sh = sb[3] - sb[1]
        py0 = min(H - sh - 108, max(next_y + 10, int(H * 0.79)))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle(
            [margin_x, py0, margin_x + sw + 74, py0 + sh + 42],
            radius=20,
            fill=(255, 252, 244, 246),
            outline=top_bar_color + (255,),
            width=6,
        )
        draw.text((margin_x + 37, py0 + 19 - sb[1]), sub_pill, font=f_sub, fill=PALETTE["navy"] + (255,))

    # Downsample 2x -> 1280x720 and save as <2MB JPEG
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    final_rgb = canvas.convert("RGB").resize(THUMBNAIL_SIZE, Image.Resampling.LANCZOS)
    if out_file.suffix.lower() == ".png":
        final_rgb.save(out_file, format="PNG", optimize=True)
    else:
        for quality in (93, 88, 82, 75):
            final_rgb.save(out_file, format="JPEG", quality=quality, optimize=True)
            if out_file.stat().st_size <= 2 * 1024 * 1024:
                break
    return out_file
