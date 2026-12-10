"""16:9 Vintage Classroom Chalkboard Renderer for 《總體經濟學小教室》 (Macro Economics Mini-Class)."""
from __future__ import annotations

from functools import lru_cache
import math
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from src.graphics.theme import load_font, wrap_text


CHALK_TONES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "gold": {"chalk": (255, 224, 102), "tint": (32, 56, 44)},
    "yellow": {"chalk": (255, 224, 102), "tint": (32, 56, 44)},
    "amber": {"chalk": (255, 214, 92), "tint": (32, 55, 44)},
    "red": {"chalk": (255, 148, 138), "tint": (42, 48, 44)},
    "coral": {"chalk": (255, 148, 138), "tint": (42, 48, 44)},
    "green": {"chalk": (132, 238, 184), "tint": (24, 58, 48)},
    "mint": {"chalk": (132, 238, 184), "tint": (24, 58, 48)},
    "blue": {"chalk": (138, 208, 255), "tint": (25, 53, 56)},
    "sky": {"chalk": (138, 208, 255), "tint": (25, 53, 56)},
    "white": {"chalk": (244, 247, 240), "tint": (28, 56, 46)},
    "navy": {"chalk": (244, 247, 240), "tint": (28, 56, 46)},
}

CHALK_WHITE = (248, 250, 244)
CHALK_SOFT = (232, 240, 234)
CHALK_MUTED = (176, 198, 186)
CHALK_YELLOW = (255, 224, 102)
CHALK_CORAL = (255, 146, 138)
CHALK_MINT = (132, 236, 184)
CHALK_SKY = (138, 206, 255)


@lru_cache(maxsize=4)
def _build_chalkboard_backdrop(size: Tuple[int, int] = (1920, 1080)) -> Image.Image:
    """
    Build a rich, tactile classroom dark-green chalkboard with warm oak wood framing,
    realistic dusty chalk smudges, wooden chalk tray, colorful chalk sticks, and felt eraser.
    Bottom 15.2% stays clean dark slate wall so 70px ASS subtitles remain razor-sharp.
    """
    w, h = size
    frame_side = max(18, int(w * 0.017))
    frame_top = max(18, int(h * 0.022))
    tray_y0 = int(h * 0.828)
    tray_h = max(18, int(h * 0.024))
    tray_y1 = tray_y0 + tray_h

    # Base dark classroom wall below tray (high contrast for burned-in subtitles)
    img = Image.new("RGB", (w, h), (15, 23, 21))

    # Build vintage green slate interior with radial vignette + fine chalk grain
    bx0, by0 = frame_side, frame_top
    bx1, by1 = w - frame_side, tray_y0
    bw, bh = bx1 - bx0, by1 - by0

    yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32)
    nx = (xx / max(1, bw - 1) - 0.5) * 2.0
    ny = (yy / max(1, bh - 1) - 0.5) * 2.0
    radial = np.clip(np.sqrt(nx * nx * 0.85 + ny * ny * 1.05), 0.0, 1.35)

    # Rich vintage dark blackboard green (#1F4236 center -> #132A22 corners)
    base_r = 31.0 - radial * 12.0
    base_g = 66.0 - radial * 24.0
    base_b = 54.0 - radial * 20.0

    rng = np.random.default_rng(20261210)
    fine_grain = rng.normal(0.0, 2.3, size=(bh, bw)).astype(np.float32)

    # Soft chalk-eraser dust clouds (low-frequency smooth patches)
    dust_small = rng.normal(0.0, 1.0, size=(max(8, bh // 48), max(8, bw // 48))).astype(np.float32)
    dust_small = np.clip(dust_small, 0.0, 2.4)
    dust_img = Image.fromarray((dust_small / 2.4 * 255).astype(np.uint8), mode="L").resize(
        (bw, bh), Image.Resampling.BICUBIC
    )
    dust_img = dust_img.filter(ImageFilter.GaussianBlur(radius=max(16, bw // 45)))
    dust_arr = (np.asarray(dust_img, dtype=np.float32) / 255.0) * 21.0

    # Subtle diagonal eraser swipe bands
    swipe = (np.sin((xx * 0.008 + yy * 0.015)) * 0.5 + 0.5) * 4.5

    r_ch = np.clip(base_r + fine_grain + dust_arr * 0.9 + swipe, 10, 88).astype(np.uint8)
    g_ch = np.clip(base_g + fine_grain + dust_arr * 1.05 + swipe * 1.1, 20, 118).astype(np.uint8)
    b_ch = np.clip(base_b + fine_grain + dust_arr * 0.95 + swipe, 16, 102).astype(np.uint8)

    slate = Image.fromarray(np.stack([r_ch, g_ch, b_ch], axis=-1), mode="RGB")

    # Very subtle chalk ruling dots on slate (classroom graph board texture)
    sdraw = ImageDraw.Draw(slate)
    dot_step = max(36, bw // 30)
    for gx in range(dot_step, bw - 20, dot_step):
        for gy in range(dot_step, bh - 20, dot_step):
            sdraw.point((gx, gy), fill=(46, 86, 72))

    # Subtle faint hand-drawn chalkboard economics mini-doodle in upper-right corner (non-distracting watermark)
    dx0, dy0 = int(bw * 0.855), int(bh * 0.095)
    d_col = (52, 92, 78)
    sdraw.line([(dx0, dy0 + 56), (dx0 + 115, dy0 + 56)], fill=d_col, width=2)
    sdraw.line([(dx0, dy0 + 56), (dx0, dy0)], fill=d_col, width=2)
    sdraw.line(
        [(dx0 + 8, dy0 + 44), (dx0 + 38, dy0 + 30), (dx0 + 64, dy0 + 38), (dx0 + 104, dy0 + 10)],
        fill=d_col,
        width=2,
    )
    sdraw.polygon(
        [(dx0 + 108, dy0 + 7), (dx0 + 96, dy0 + 8), (dx0 + 103, dy0 + 18)],
        fill=d_col,
    )

    img.paste(slate, (bx0, by0))

    # Inner dark bevel shadow cast by wooden frame onto slate
    shadow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shdraw = ImageDraw.Draw(shadow_layer)
    shdraw.rectangle([bx0, by0, bx1, by0 + 16], fill=(6, 14, 11, 130))
    shdraw.rectangle([bx0, by0, bx0 + 16, by1], fill=(6, 14, 11, 120))
    shdraw.rectangle([bx1 - 16, by0, bx1, by1], fill=(6, 14, 11, 120))
    shdraw.rectangle([bx0, by1 - 14, bx1, by1], fill=(6, 14, 11, 95))
    # Drop shadow beneath wooden chalk tray onto dark lower wall
    shdraw.rectangle([0, tray_y1, w, min(h, tray_y1 + 26)], fill=(4, 8, 7, 175))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=9))
    img = Image.alpha_composite(img.convert("RGBA"), shadow_layer).convert("RGB")

    draw = ImageDraw.Draw(img)

    # Warm oak wood frame (top, left, right) with subtle wood-grain lines
    wood_main = (116, 76, 46)
    wood_dark = (74, 46, 26)
    wood_hi = (146, 99, 62)

    # Top bar
    draw.rectangle([0, 0, w, frame_top], fill=wood_main)
    draw.line([(0, 2), (w, 2)], fill=wood_hi, width=3)
    draw.line([(0, frame_top - 3), (w, frame_top - 3)], fill=wood_dark, width=4)
    for gy in range(6, frame_top - 5, 5):
        draw.line([(0, gy), (w, gy)], fill=(104, 67, 40), width=1)

    # Left & Right bars
    draw.rectangle([0, 0, frame_side, tray_y1], fill=wood_main)
    draw.rectangle([w - frame_side, 0, w, tray_y1], fill=wood_main)
    draw.line([(frame_side - 3, frame_top), (frame_side - 3, tray_y0)], fill=wood_dark, width=4)
    draw.line([(w - frame_side + 2, frame_top), (w - frame_side + 2, tray_y0)], fill=wood_dark, width=4)
    draw.line([(3, 0), (3, tray_y1)], fill=wood_hi, width=2)
    draw.line([(w - 4, 0), (w - 4, tray_y1)], fill=wood_dark, width=3)

    # Subtle miter corner joints
    draw.line([(0, 0), (frame_side, frame_top)], fill=wood_dark, width=2)
    draw.line([(w, 0), (w - frame_side, frame_top)], fill=wood_dark, width=2)

    # Wooden Chalk Tray / Ledge across bottom of blackboard
    draw.rectangle([0, tray_y0, w, tray_y1], fill=(124, 82, 50))
    draw.rectangle([0, tray_y0, w, tray_y0 + 6], fill=(154, 106, 68))
    draw.rectangle([0, tray_y1 - 6, w, tray_y1], fill=(72, 44, 24))
    draw.line([(frame_side, tray_y0 + 7), (w - frame_side, tray_y0 + 7)], fill=(92, 58, 34), width=2)

    # Classroom Props resting on the wooden chalk tray (right side):
    # 1. Classic wooden-backed blackboard eraser
    er_w = int(w * 0.068)
    er_h = max(20, int(h * 0.022))
    er_x1 = w - frame_side - int(w * 0.045)
    er_x0 = er_x1 - er_w
    er_y1 = tray_y0 + 3
    er_y0 = er_y1 - er_h
    # Dark charcoal felt bottom + dusty edge
    draw.rounded_rectangle([er_x0, er_y0 + er_h // 2, er_x1, er_y1], radius=3, fill=(58, 62, 64))
    draw.line([(er_x0 + 4, er_y1 - 2), (er_x1 - 4, er_y1 - 2)], fill=(195, 206, 200), width=2)
    # Warm cedar wooden handle top
    draw.rounded_rectangle([er_x0 + 2, er_y0, er_x1 - 2, er_y0 + er_h // 2 + 2], radius=4, fill=(166, 118, 76))
    draw.line([(er_x0 + 5, er_y0 + 3), (er_x1 - 5, er_y0 + 3)], fill=(196, 148, 102), width=2)

    # 2. Three colorful chalk sticks resting next to the eraser
    chalk_y1 = tray_y0 + 2
    chalk_h = max(8, int(h * 0.0085))
    sticks = [
        (er_x0 - int(w * 0.070), int(w * 0.044), CHALK_WHITE, (206, 212, 204)),
        (er_x0 - int(w * 0.122), int(w * 0.038), CHALK_YELLOW, (214, 184, 72)),
        (er_x0 - int(w * 0.168), int(w * 0.032), CHALK_CORAL, (212, 112, 104)),
    ]
    for sx, sw, col_hi, col_sh in sticks:
        draw.rounded_rectangle([sx, chalk_y1 - chalk_h, sx + sw, chalk_y1], radius=3, fill=col_hi)
        draw.line([(sx + 2, chalk_y1 - 2), (sx + sw - 2, chalk_y1 - 2)], fill=col_sh, width=2)

    # Subtle chalk dust smudge along tray near eraser
    draw.line(
        [(er_x0 - int(w * 0.18), tray_y0 + 2), (er_x1 + 14, tray_y0 + 2)],
        fill=(188, 198, 190),
        width=1,
    )

    return img


def _draw_chalk_line(
    draw: ImageDraw.ImageDraw,
    start: Tuple[int, int],
    end: Tuple[int, int],
    color: Tuple[int, int, int],
    width: int = 3,
    dashed: bool = False,
) -> None:
    """Draw a slightly organic double-stroke chalk line (solid or dashed)."""
    x0, y0 = start
    x1, y1 = end
    soft = tuple(max(24, int(c * 0.65)) for c in color)
    if not dashed:
        draw.line([(x0, y0 + 1), (x1, y1 + 1)], fill=soft, width=max(1, width))
        draw.line([(x0, y0), (x1, y1)], fill=color, width=width)
        return

    dist = math.hypot(x1 - x0, y1 - y0)
    if dist < 1:
        return
    dash_len = 16.0
    gap_len = 10.0
    step = dash_len + gap_len
    n_dashes = int(dist // step) + 1
    ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
    for i in range(n_dashes):
        d0 = i * step
        d1 = min(dist, d0 + dash_len)
        if d1 <= d0:
            break
        p0 = (int(x0 + ux * d0), int(y0 + uy * d0))
        p1 = (int(x0 + ux * d1), int(y0 + uy * d1))
        draw.line([p0, p1], fill=color, width=width)


def _draw_chalk_box(
    draw: ImageDraw.ImageDraw,
    rect: Tuple[int, int, int, int],
    color: Tuple[int, int, int],
    fill: Tuple[int, int, int] | None = None,
    radius: int = 16,
    width: int = 3,
) -> None:
    """Draw a hand-sketched double-outline chalkboard card (distinct from crisp paper slides)."""
    x0, y0, x1, y1 = rect
    soft = tuple(max(28, int(c * 0.55)) for c in color)
    if fill is not None:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill)
    # Outer faint chalk halo + main crisp chalk outline
    draw.rounded_rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], radius=radius + 1, outline=soft, width=1)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, outline=color, width=width)
    # Corner hand-drawn chalk accent ticks
    draw.rounded_rectangle([x0 + 5, y0 + 5, x1 - 5, y1 - 5], radius=max(6, radius - 4), outline=soft, width=1)


def _draw_chalk_arrow(
    draw: ImageDraw.ImageDraw,
    x0: int,
    x1: int,
    cy: int,
    color: Tuple[int, int, int] = CHALK_YELLOW,
) -> None:
    """Draw an energetic hand-sketched chalk arrow pointing left-to-right."""
    _draw_chalk_line(draw, (x0, cy), (x1 - 14, cy), color=color, width=6)
    # Slightly organic double-stroke arrowhead
    head = [(x1, cy), (x1 - 22, cy - 14), (x1 - 16, cy), (x1 - 22, cy + 14)]
    draw.polygon(head, fill=color)


def _draw_chalk_star(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    outer_r: int = 13,
    inner_r: int = 6,
    color: Tuple[int, int, int] = CHALK_YELLOW,
) -> None:
    """Draw a clean 5-point chalk star using pure Pillow polygons (zero missing glyph risk)."""
    pts = []
    for i in range(10):
        angle = -math.pi / 2 + i * (math.pi / 5)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    draw.polygon(pts, fill=color)


def render_macro_chalkboard_frame(
    visual: Dict[str, Any],
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 1.0,
    chapter_label: str = "",
) -> Image.Image:
    """
    Render the signature 16:9 《總體經濟學小教室》 Classroom Chalkboard scene.
    Visual keys supported:
      - kicker (optional): top-left chalk pill (default: "總體經濟學小教室 · MACRO CLASSROOM")
      - lesson_tag (optional): top-right corner chalk label (falls back to chapter_label)
      - title: chalkboard main headline (chalk white + yellow double underline)
      - formula (optional, alias subtitle): core macro formula shown inside a dashed yellow chalk box
      - steps (or nodes): list of 2-4 step dicts {step, title, detail, metric?, tone?}
      - takeaway (optional, alias note): bottom yellow-chalk Taiwan wallet / key memo strip
    """
    w, h = size
    canvas = _build_chalkboard_backdrop(size).copy()
    draw = ImageDraw.Draw(canvas)

    margin_x = int(w * 0.055)
    board_right = w - margin_x
    content_w = board_right - margin_x

    # 1. Top Classroom Header Row
    kicker = str(visual.get("kicker", "總體經濟學小教室 · MACRO CLASSROOM")).strip()
    lesson_tag = str(visual.get("lesson_tag") or chapter_label or "底層邏輯教室").strip()

    header_y = int(h * 0.052)
    kicker_font = load_font("sans_bold", max(20, int(h * 0.022)))
    kb = draw.textbbox((0, 0), kicker, font=kicker_font)
    kw, kh = kb[2] - kb[0], kb[3] - kb[1]
    pill_w = kw + 56
    pill_h = kh + 20
    _draw_chalk_box(
        draw,
        (margin_x, header_y, margin_x + pill_w, header_y + pill_h),
        color=CHALK_YELLOW,
        fill=(38, 62, 46),
        radius=12,
        width=2,
    )
    _draw_chalk_star(draw, margin_x + 22, header_y + pill_h // 2, outer_r=9, inner_r=4, color=CHALK_YELLOW)
    draw.text(
        (margin_x + 38 - kb[0], header_y + 10 - kb[1]),
        kicker,
        font=kicker_font,
        fill=CHALK_YELLOW,
    )

    if lesson_tag:
        tag_font = load_font("sans_bold", max(19, int(h * 0.020)))
        tb = draw.textbbox((0, 0), lesson_tag, font=tag_font)
        tw = tb[2] - tb[0]
        draw.text((board_right - tw, header_y + 10 - tb[1]), lesson_tag, font=tag_font, fill=CHALK_MUTED)

    # 2. Chalk Headline + Hand-Drawn Yellow Double Underline
    title = str(visual.get("title", "總體經濟學小教室：看懂底層傳導邏輯")).strip()
    title_font = load_font("sans_bold", max(40, int(h * 0.044)))
    title_y = int(h * 0.118)
    title_lines = wrap_text(draw, title, title_font, content_w, max_lines=1)
    title_text = title_lines[0] if title_lines else title
    tb = draw.textbbox((0, 0), title_text, font=title_font)
    title_w = tb[2] - tb[0]
    title_h = tb[3] - tb[1]

    # Subtle chalk dust halo behind title
    draw.text((margin_x + 1, title_y + 2 - tb[1]), title_text, font=title_font, fill=(70, 96, 84))
    draw.text((margin_x - tb[0], title_y - tb[1]), title_text, font=title_font, fill=CHALK_WHITE)

    ul_y = title_y + title_h + 10
    ul_end = min(board_right, margin_x + title_w + 18)
    _draw_chalk_line(draw, (margin_x, ul_y), (ul_end, ul_y), color=CHALK_YELLOW, width=4)
    _draw_chalk_line(draw, (margin_x + 6, ul_y + 7), (ul_end - 24, ul_y + 6), color=(212, 186, 86), width=2)

    # 3. Optional Core Macro Formula Strip (Dashed Yellow Chalk Box)
    formula = str(visual.get("formula") or visual.get("subtitle") or "").strip().replace("->", "→")
    steps_top = int(h * 0.215)
    if formula:
        box_y0 = int(h * 0.194)
        box_h = int(h * 0.064)
        box_y1 = box_y0 + box_h
        # Dashed chalk border
        draw.rounded_rectangle([margin_x, box_y0, board_right, box_y1], radius=12, fill=(24, 54, 43))
        _draw_chalk_line(draw, (margin_x + 10, box_y0), (board_right - 10, box_y0), CHALK_YELLOW, width=2, dashed=True)
        _draw_chalk_line(draw, (margin_x + 10, box_y1), (board_right - 10, box_y1), CHALK_YELLOW, width=2, dashed=True)
        _draw_chalk_line(draw, (margin_x, box_y0 + 10), (margin_x, box_y1 - 10), CHALK_YELLOW, width=2, dashed=True)
        _draw_chalk_line(draw, (board_right, box_y0 + 10), (board_right, box_y1 - 10), CHALK_YELLOW, width=2, dashed=True)

        f_font = load_font("sans_bold", max(25, int(h * 0.0265)))
        f_lines = wrap_text(draw, formula, f_font, content_w - 48, max_lines=1)
        f_str = f_lines[0] if f_lines else formula
        fb = draw.textbbox((0, 0), f_str, font=f_font)
        fh = fb[3] - fb[1]
        draw.text(
            (margin_x + 28 - fb[0], box_y0 + (box_h - fh) // 2 - fb[1]),
            f_str,
            font=f_font,
            fill=CHALK_YELLOW,
        )
        steps_top = box_y1 + int(h * 0.024)

    # 4. Step-by-Step Chalkboard Diagram (2-4 steps, left-to-right chalk write reveal)
    raw_steps = visual.get("steps") or visual.get("nodes") or []
    steps: List[Dict[str, Any]] = list(raw_steps)[:4]
    n = len(steps)

    takeaway = str(visual.get("takeaway") or visual.get("note") or "").strip()
    steps_bottom = int(h * 0.682) if takeaway else int(h * 0.778)

    if n >= 2:
        arrow_gap = 60 if n <= 3 else 52
        card_w = (content_w - arrow_gap * (n - 1)) // n
        card_mid_y = (steps_top + steps_bottom) // 2

        default_tones = ["yellow", "sky", "mint", "coral"]
        num_font = load_font("sans_bold", max(22, int(h * 0.024)))
        step_lbl_font = load_font("sans_bold", max(18, int(h * 0.019)))
        st_title_font = load_font("sans_bold", max(28, int(h * 0.029)))
        st_body_font = load_font("sans", max(22, int(h * 0.0235)))
        metric_font = load_font("sans_bold", max(23, int(h * 0.024)))

        for i, item in enumerate(steps):
            threshold = (i / float(max(1, n))) * 0.72
            revealed = progress >= threshold
            tone_key = str(item.get("tone", default_tones[i % len(default_tones)])).lower()
            tone = CHALK_TONES.get(tone_key, CHALK_TONES["yellow"])
            chalk_col = tone["chalk"]
            tint_col = tone["tint"]

            x0 = margin_x + i * (card_w + arrow_gap)
            x1 = x0 + card_w

            # Hand-drawn chalk arrow connecting from previous step
            if i > 0 and revealed:
                _draw_chalk_arrow(draw, x0 - arrow_gap + 8, x0 - 8, card_mid_y, color=CHALK_YELLOW)

            if not revealed:
                # Subtle dashed outline placeholder on blackboard before chalk writes it
                _draw_chalk_line(draw, (x0 + 14, steps_top), (x1 - 14, steps_top), (54, 88, 74), width=2, dashed=True)
                _draw_chalk_line(draw, (x0 + 14, steps_bottom), (x1 - 14, steps_bottom), (54, 88, 74), width=2, dashed=True)
                continue

            _draw_chalk_box(
                draw,
                (x0, steps_top, x1, steps_bottom),
                color=chalk_col,
                fill=tint_col,
                radius=18,
                width=3,
            )

            inner_x = x0 + 24
            inner_w = card_w - 48

            # Numbered chalk circle + step label
            circ_r = 20
            cx_c = inner_x + circ_r
            cy_c = steps_top + 38
            draw.ellipse(
                [cx_c - circ_r, cy_c - circ_r, cx_c + circ_r, cy_c + circ_r],
                outline=chalk_col,
                fill=(22, 46, 38),
                width=3,
            )
            num_str = str(i + 1)
            nb = draw.textbbox((0, 0), num_str, font=num_font)
            draw.text(
                (cx_c - (nb[2] - nb[0]) // 2 - nb[0], cy_c - (nb[3] - nb[1]) // 2 - nb[1]),
                num_str,
                font=num_font,
                fill=chalk_col,
            )

            step_lbl = str(item.get("step", f"STEP 0{i + 1}")).strip()
            sb = draw.textbbox((0, 0), step_lbl, font=step_lbl_font)
            draw.text((cx_c + circ_r + 14, cy_c - (sb[3] - sb[1]) // 2 - sb[1]), step_lbl, font=step_lbl_font, fill=CHALK_MUTED)

            # Chalk divider under step header
            div_y = steps_top + 70
            _draw_chalk_line(draw, (inner_x, div_y), (x1 - 24, div_y), color=tuple(int(c * 0.55) for c in chalk_col), width=2)

            # Step title in pastel chalk
            cy = div_y + 18
            st_title = str(item.get("title", "")).strip()
            for line in wrap_text(draw, st_title, st_title_font, inner_w, max_lines=2):
                bb = draw.textbbox((0, 0), line, font=st_title_font)
                draw.text((inner_x - bb[0], cy - bb[1]), line, font=st_title_font, fill=chalk_col)
                cy += (bb[3] - bb[1]) + 10

            # Step detail in crisp chalk white
            detail = str(item.get("detail", "")).strip()
            metric = str(item.get("metric", "")).strip()
            body_limit_y = (steps_bottom - 86) if metric else (steps_bottom - 26)
            if detail:
                cy += 12
                for line in wrap_text(draw, detail, st_body_font, inner_w, max_lines=5):
                    if cy > body_limit_y:
                        break
                    bb = draw.textbbox((0, 0), line, font=st_body_font)
                    draw.text((inner_x - bb[0], cy - bb[1]), line, font=st_body_font, fill=CHALK_SOFT)
                    cy += (bb[3] - bb[1]) + 10

            # Bottom chalk takeaway pill inside card
            if metric:
                m_y0 = steps_bottom - 72
                m_y1 = steps_bottom - 18
                draw.rounded_rectangle([inner_x, m_y0, x1 - 24, m_y1], radius=10, fill=chalk_col)
                mb = draw.textbbox((0, 0), metric, font=metric_font)
                mw, mh = mb[2] - mb[0], mb[3] - mb[1]
                draw.text(
                    (inner_x + (inner_w - mw) // 2 - mb[0], m_y0 + ((m_y1 - m_y0) - mh) // 2 - mb[1]),
                    metric,
                    font=metric_font,
                    fill=(18, 34, 28),
                )

    # 5. Bottom "重點筆記 / 台灣荷包筆記" Strip (revealed at final stage, clear of chalk tray & eraser!)
    if takeaway and progress >= 0.78:
        note_y0 = int(h * 0.706)
        note_y1 = int(h * 0.784)
        _draw_chalk_box(
            draw,
            (margin_x, note_y0, board_right, note_y1),
            color=CHALK_YELLOW,
            fill=(34, 60, 44),
            radius=14,
            width=2,
        )
        star_x = margin_x + 30
        star_y = (note_y0 + note_y1) // 2
        _draw_chalk_star(draw, star_x, star_y, outer_r=14, inner_r=6, color=CHALK_YELLOW)

        note_label = str(visual.get("takeaway_label", "重點筆記")).strip()
        lbl_font = load_font("sans_bold", max(21, int(h * 0.022)))
        lb = draw.textbbox((0, 0), note_label, font=lbl_font)
        lw, lh = lb[2] - lb[0], lb[3] - lb[1]
        tag_x0 = star_x + 24
        tag_x1 = tag_x0 + lw + 26
        tag_y0 = star_y - (lh + 14) // 2
        tag_y1 = tag_y0 + lh + 14
        draw.rounded_rectangle([tag_x0, tag_y0, tag_x1, tag_y1], radius=8, fill=CHALK_YELLOW)
        draw.text((tag_x0 + 13 - lb[0], tag_y0 + 7 - lb[1]), note_label, font=lbl_font, fill=(20, 36, 28))

        note_font = load_font("sans_bold", max(23, int(h * 0.024)))
        note_x = tag_x1 + 20
        note_max_w = board_right - note_x - 24
        note_lines = wrap_text(draw, takeaway, note_font, note_max_w, max_lines=2)
        if len(note_lines) == 1:
            nb = draw.textbbox((0, 0), note_lines[0], font=note_font)
            nh = nb[3] - nb[1]
            draw.text((note_x - nb[0], star_y - nh // 2 - nb[1]), note_lines[0], font=note_font, fill=CHALK_WHITE)
        else:
            ny = note_y0 + 12
            for line in note_lines:
                nb = draw.textbbox((0, 0), line, font=note_font)
                draw.text((note_x - nb[0], ny - nb[1]), line, font=note_font, fill=CHALK_WHITE)
                ny += (nb[3] - nb[1]) + 8

    return canvas
