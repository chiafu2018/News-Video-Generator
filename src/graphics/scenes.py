"""16:9 Programmatic Documentary Scene Renderers (Zero GPU image gen, crisp Traditional Chinese)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterator, Tuple

import numpy as np
from PIL import Image, ImageDraw

from src.graphics.chalkboard import render_macro_chalkboard_frame
from src.graphics.charts import render_data_chart_frame
from src.graphics.theme import (
    PALETTE,
    TONE_COLORS,
    create_editorial_canvas,
    draw_badge,
    draw_callout_overlay,
    draw_shadow_card,
    ease_in_out_cubic,
    ease_out_cubic,
    load_font,
    wrap_text,
)


SCENE_RENDERER_VERSION = 5


# ---------------------------------------------------------------------------
# 1. Chapter Card (Documentary Act Divider)
# ---------------------------------------------------------------------------
def render_chapter_card_frame(
    visual: Dict[str, Any],
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 1.0,
    chapter_label: str = "",
) -> Image.Image:
    w, h = size
    canvas = create_editorial_canvas(size, variant="navy")
    draw = ImageDraw.Draw(canvas)

    p = ease_out_cubic(progress)
    act_num = str(visual.get("act_label", chapter_label or "CHAPTER")).strip()
    title = str(visual.get("title", "")).strip()
    subtitle = str(visual.get("subtitle", "")).strip()
    act_index = int(visual.get("act_index", 1) or 1)
    total_acts = max(act_index, int(visual.get("total_acts", 5) or 5))

    margin_x = int(w * 0.09)

    # Top 5-Act progress indicator pills
    bar_y = int(h * 0.14)
    total_bar_w = w - margin_x * 2
    gap = 18
    seg_w = (total_bar_w - gap * (total_acts - 1)) // total_acts
    for i in range(1, total_acts + 1):
        sx0 = margin_x + (i - 1) * (seg_w + gap)
        if i < act_index:
            fill = (108, 128, 158)
        elif i == act_index:
            fill = PALETTE["gold"]
        else:
            fill = (42, 60, 88)
        draw.rounded_rectangle([sx0, bar_y, sx0 + seg_w, bar_y + 10], radius=5, fill=fill)

    # Act badge
    badge_font = load_font("sans_bold", max(22, int(h * 0.026)))
    badge_y = int(h * 0.31)
    draw_badge(
        draw,
        (margin_x, badge_y),
        act_num.upper(),
        badge_font,
        bg_color=PALETTE["gold"],
        text_color=PALETTE["navy"],
        pad_x=24,
        pad_y=10,
    )

    # Animated amber horizontal rule
    rule_y = int(h * 0.405)
    rule_max_w = int(w * 0.24)
    draw.rectangle([margin_x, rule_y, margin_x + max(12, int(rule_max_w * p)), rule_y + 6], fill=PALETTE["gold"])

    # Main serif headline
    title_font = load_font("serif_bold", max(52, int(h * 0.072)))
    title_lines = wrap_text(draw, title, title_font, w - margin_x * 2, max_lines=2)
    cy = int(h * 0.445) + int((1.0 - p) * 22)
    for line in title_lines:
        bbox = draw.textbbox((0, 0), line, font=title_font)
        draw.text((margin_x, cy - bbox[1]), line, font=title_font, fill=PALETTE["white"])
        cy += (bbox[3] - bbox[1]) + 18

    # Subtitle
    if subtitle:
        sub_font = load_font("sans", max(26, int(h * 0.030)))
        sub_lines = wrap_text(draw, subtitle, sub_font, int(w * 0.72), max_lines=2)
        cy += 18
        for line in sub_lines:
            bbox = draw.textbbox((0, 0), line, font=sub_font)
            draw.text((margin_x, cy - bbox[1]), line, font=sub_font, fill=(198, 210, 226))
            cy += (bbox[3] - bbox[1]) + 10

    return canvas


# ---------------------------------------------------------------------------
# 2. Newspaper Clipping with Animated Yellow Highlighter Sweep (Vox / Johnny Harris)
# ---------------------------------------------------------------------------
def render_newspaper_highlight_frame(
    visual: Dict[str, Any],
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 1.0,
    chapter_label: str = "",
) -> Image.Image:
    w, h = size
    kicker = str(visual.get("kicker", "PRESS ARCHIVE · 焦點新聞剪報")).strip()
    canvas = create_editorial_canvas(size, variant="paper", kicker=kicker, chapter_label=chapter_label)

    # Newspaper clipping card centered cleanly above subtitle safe band
    card_x0 = int(w * 0.10)
    card_x1 = int(w * 0.90)
    card_y0 = int(h * 0.125)
    card_y1 = int(h * 0.835)
    draw_shadow_card(
        canvas,
        (card_x0, card_y0, card_x1, card_y1),
        radius=12,
        fill=(255, 253, 246),
        outline=(205, 196, 178),
        outline_width=2,
        shadow_offset=(8, 14),
        shadow_blur=24,
        shadow_alpha=52,
    )

    draw = ImageDraw.Draw(canvas)
    pad_x = 68
    cx = card_x0 + pad_x
    content_w = (card_x1 - card_x0) - pad_x * 2

    # Masthead & Date row
    source = str(visual.get("source", "FINANCIAL DISPATCH")).strip()
    date_str = str(visual.get("date", "")).strip()
    mast_font = load_font("serif_bold", max(24, int(h * 0.028)))
    date_font = load_font("sans_bold", max(19, int(h * 0.021)))

    top_y = card_y0 + 38
    draw.text((cx, top_y), source, font=mast_font, fill=PALETTE["navy"])
    if date_str:
        db = draw.textbbox((0, 0), date_str, font=date_font)
        draw.text((card_x1 - pad_x - (db[2] - db[0]), top_y + 6), date_str, font=date_font, fill=PALETTE["muted"])

    # Classic double newspaper masthead rule
    rule_y = top_y + 48
    draw.line([(cx, rule_y), (card_x1 - pad_x, rule_y)], fill=PALETTE["navy"], width=4)
    draw.line([(cx, rule_y + 7), (card_x1 - pad_x, rule_y + 7)], fill=PALETTE["navy"], width=1)

    # Bold Newspaper Headline
    headline = str(visual.get("headline", "")).strip()
    head_font = load_font("serif_bold", max(40, int(h * 0.048)))
    head_lines = wrap_text(draw, headline, head_font, content_w, max_lines=2)
    cy = rule_y + 28
    for line in head_lines:
        bbox = draw.textbbox((0, 0), line, font=head_font)
        draw.text((cx, cy - bbox[1]), line, font=head_font, fill=PALETTE["ink"])
        cy += (bbox[3] - bbox[1]) + 14

    cy += 18
    draw.line([(cx, cy), (cx + int(content_w * 0.25), cy)], fill=PALETTE["gold"], width=4)
    cy += 24

    # Excerpt text + Highlighted key quote
    body_before = str(visual.get("body_before", "")).strip()
    highlight_text = str(visual.get("highlight_text", "")).strip()
    body_after = str(visual.get("body_after", "")).strip()

    body_font = load_font("serif", max(26, int(h * 0.029)))
    hi_font = load_font("serif_bold", max(30, int(h * 0.034)))

    if body_before:
        for line in wrap_text(draw, body_before, body_font, content_w, max_lines=2):
            bbox = draw.textbbox((0, 0), line, font=body_font)
            draw.text((cx, cy - bbox[1]), line, font=body_font, fill=(92, 98, 108))
            cy += (bbox[3] - bbox[1]) + 14
        cy += 10

    # Render animated golden highlighter behind highlight_text!
    if highlight_text:
        hi_lines = wrap_text(draw, highlight_text, hi_font, content_w - 24, max_lines=3)
        hi_progress = ease_in_out_cubic((progress - 0.12) / 0.68)

        # Compute total width across highlight lines so sweep flows continuously line 1 -> line 2 -> line 3
        line_boxes = []
        total_span_w = 0
        for line in hi_lines:
            bbox = draw.textbbox((0, 0), line, font=hi_font)
            lw = bbox[2] - bbox[0]
            lh = bbox[3] - bbox[1]
            line_boxes.append((line, bbox, lw, lh))
            total_span_w += lw

        sweep_pixels = hi_progress * max(1, total_span_w)
        consumed = 0.0

        # Draw highlight bars first, then crisp dark ink text over them
        for line, bbox, lw, lh in line_boxes:
            remain = max(0.0, min(float(lw), sweep_pixels - consumed))
            if remain > 1.0:
                draw.rounded_rectangle(
                    [cx - 8, cy - 4, cx + int(remain) + 8, cy + lh + 8],
                    radius=6,
                    fill=PALETTE["highlighter"],
                )
            draw.text((cx - bbox[0], cy - bbox[1]), line, font=hi_font, fill=PALETTE["navy"])
            consumed += lw
            cy += lh + 20

    if body_after and cy < card_y1 - 95:
        cy += 6
        for line in wrap_text(draw, body_after, body_font, content_w, max_lines=2):
            if cy > card_y1 - 75:
                break
            bbox = draw.textbbox((0, 0), line, font=body_font)
            draw.text((cx, cy - bbox[1]), line, font=body_font, fill=(92, 98, 108))
            cy += (bbox[3] - bbox[1]) + 14

    # Optional bottom-right editorial stamp / annotation badge
    stamp = str(visual.get("stamp", "")).strip()
    if stamp and progress >= 0.65:
        tone = str(visual.get("stamp_tone", "red")).lower()
        tone_rgb = TONE_COLORS.get(tone, TONE_COLORS["red"])["accent"]
        stamp_font = load_font("sans_bold", max(22, int(h * 0.025)))
        sb = draw.textbbox((0, 0), stamp, font=stamp_font)
        sw = (sb[2] - sb[0]) + 40
        draw_badge(
            draw,
            (card_x1 - pad_x - sw, card_y1 - 76),
            stamp,
            stamp_font,
            bg_color=tone_rgb,
            pad_x=20,
            pad_y=10,
        )

    return canvas


# ---------------------------------------------------------------------------
# 3. Timeline (Event Reconstruction)
# ---------------------------------------------------------------------------
def render_timeline_frame(
    visual: Dict[str, Any],
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 1.0,
    chapter_label: str = "",
) -> Image.Image:
    w, h = size
    kicker = str(visual.get("kicker", "TIMELINE · 事件關鍵時間軸")).strip()
    canvas = create_editorial_canvas(size, variant="paper", kicker=kicker, chapter_label=chapter_label)
    draw = ImageDraw.Draw(canvas)

    margin_x = int(w * 0.055)
    title = str(visual.get("title", "事件時間軸還原")).strip()
    title_font = load_font("serif_bold", max(38, int(h * 0.045)))
    draw.text((margin_x, int(h * 0.105)), title, font=title_font, fill=PALETTE["navy"])

    events = visual.get("events", [])[:5]
    n = len(events)
    if n < 2:
        return canvas

    track_y = int(h * 0.355)
    # Card sizing (compute first so horizontal track starts/ends dead-center on outer nodes)
    gap = 26
    total_w = (w - margin_x * 2) - gap * (n - 1)
    card_w = total_w // n
    card_top = int(h * 0.42)
    card_bottom = int(h * 0.825)
    node_xs = [margin_x + i * (card_w + gap) + card_w // 2 for i in range(n)]
    track_x0 = node_xs[0]
    track_x1 = node_xs[-1]

    # Background track + animated progress track
    draw.line([(track_x0, track_y), (track_x1, track_y)], fill=PALETTE["card_border"], width=8)
    p_track = ease_out_cubic(min(1.0, progress / 0.85))
    active_x = int(track_x0 + (track_x1 - track_x0) * p_track)
    draw.line([(track_x0, track_y), (active_x, track_y)], fill=PALETTE["navy"], width=8)

    date_font = load_font("sans_bold", max(22, int(h * 0.025)))
    card_title_font = load_font("sans_bold", max(23, int(h * 0.026)))
    card_body_font = load_font("sans", max(19, int(h * 0.021)))

    for i, ev in enumerate(events):
        threshold = (i / max(1, n)) * 0.72
        revealed = progress >= threshold
        is_highlight = bool(ev.get("highlight"))
        tone_key = str(ev.get("tone", "red" if is_highlight else "navy")).lower()
        accent = TONE_COLORS.get(tone_key, TONE_COLORS["navy"])["accent"]

        cx_card0 = margin_x + i * (card_w + gap)
        cx_card1 = cx_card0 + card_w
        nx = (cx_card0 + cx_card1) // 2

        # Draw milestone date pill above the track
        date_str = str(ev.get("date", "")).strip()
        if date_str:
            db = draw.textbbox((0, 0), date_str, font=date_font)
            dw = (db[2] - db[0]) + 32
            pill_bg = accent if revealed else PALETTE["card_border"]
            draw_badge(
                draw,
                (nx - dw // 2, track_y - 74),
                date_str,
                date_font,
                bg_color=pill_bg,
                text_color=PALETTE["white"] if revealed else PALETTE["muted"],
                pad_x=16,
                pad_y=8,
            )

        # Milestone circle on track
        r = 16 if is_highlight else 13
        draw.ellipse(
            [nx - r, track_y - r, nx + r, track_y + r],
            fill=accent if revealed else PALETTE["paper_bg"],
            outline=PALETTE["navy"] if revealed else PALETTE["card_border"],
            width=4,
        )

        # Vertical stem to card
        draw.line(
            [(nx, track_y + r), (nx, card_top)],
            fill=accent if revealed else PALETTE["card_border"],
            width=3,
        )

        if not revealed:
            continue

        # Event card
        draw_shadow_card(
            canvas,
            (cx_card0, card_top, cx_card1, card_bottom),
            radius=18,
            fill=PALETTE["card_bg"],
            outline=accent if is_highlight else PALETTE["card_border"],
            outline_width=4 if is_highlight else 2,
        )
        draw = ImageDraw.Draw(canvas)
        # Top accent strip
        draw.rounded_rectangle([cx_card0 + 18, card_top + 16, cx_card1 - 18, card_top + 24], radius=4, fill=accent)

        inner_x = cx_card0 + 24
        inner_w = card_w - 48
        cy = card_top + 44

        ev_title = str(ev.get("title", "")).strip()
        for line in wrap_text(draw, ev_title, card_title_font, inner_w, max_lines=3):
            bbox = draw.textbbox((0, 0), line, font=card_title_font)
            draw.text((inner_x, cy - bbox[1]), line, font=card_title_font, fill=PALETTE["navy"])
            cy += (bbox[3] - bbox[1]) + 10

        ev_desc = str(ev.get("detail", "")).strip()
        if ev_desc:
            cy += 12
            for line in wrap_text(draw, ev_desc, card_body_font, inner_w, max_lines=5):
                if cy > card_bottom - 38:
                    break
                bbox = draw.textbbox((0, 0), line, font=card_body_font)
                draw.text((inner_x, cy - bbox[1]), line, font=card_body_font, fill=PALETTE["muted"])
                cy += (bbox[3] - bbox[1]) + 9

    return canvas


# ---------------------------------------------------------------------------
# 4. Causal / Supply-Chain Transmission Flow Diagram
# ---------------------------------------------------------------------------
def render_causal_flow_frame(
    visual: Dict[str, Any],
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 1.0,
    chapter_label: str = "",
) -> Image.Image:
    w, h = size
    kicker = str(visual.get("kicker", "IMPACT CHAIN · 商業與權力傳導鏈")).strip()
    canvas = create_editorial_canvas(size, variant="paper", kicker=kicker, chapter_label=chapter_label)
    draw = ImageDraw.Draw(canvas)

    margin_x = int(w * 0.055)
    title = str(visual.get("title", "衝擊傳導路徑")).strip()
    subtitle = str(visual.get("subtitle", "")).strip()

    title_font = load_font("serif_bold", max(38, int(h * 0.045)))
    sub_font = load_font("sans", max(22, int(h * 0.024)))
    draw.text((margin_x, int(h * 0.105)), title, font=title_font, fill=PALETTE["navy"])
    if subtitle:
        draw.text((margin_x, int(h * 0.168)), subtitle, font=sub_font, fill=PALETTE["muted"])

    nodes = visual.get("nodes", [])[:4]
    n = len(nodes)
    if n < 2:
        return canvas

    arrow_gap = 64
    card_w = ((w - margin_x * 2) - arrow_gap * (n - 1)) // n
    card_top = int(h * 0.255)
    card_bottom = int(h * 0.815)
    card_mid_y = (card_top + card_bottom) // 2

    step_font = load_font("sans_bold", max(19, int(h * 0.021)))
    node_title_font = load_font("sans_bold", max(26, int(h * 0.029)))
    node_body_font = load_font("sans", max(20, int(h * 0.022)))
    metric_font = load_font("sans_bold", max(24, int(h * 0.027)))

    for i, node in enumerate(nodes):
        threshold = (i / max(1, n)) * 0.72
        revealed = progress >= threshold
        tone_key = str(node.get("tone", "navy")).lower()
        tone = TONE_COLORS.get(tone_key, TONE_COLORS["navy"])

        x0 = margin_x + i * (card_w + arrow_gap)
        x1 = x0 + card_w

        # Connecting arrow from previous card
        if i > 0 and revealed:
            ax0 = x0 - arrow_gap + 10
            ax1 = x0 - 12
            draw.line([(ax0, card_mid_y), (ax1 - 12, card_mid_y)], fill=PALETTE["navy"], width=6)
            draw.polygon(
                [(ax1, card_mid_y), (ax1 - 18, card_mid_y - 12), (ax1 - 18, card_mid_y + 12)],
                fill=PALETTE["navy"],
            )

        if not revealed:
            # Subtle ghost placeholder
            draw.rounded_rectangle(
                [x0, card_top, x1, card_bottom],
                radius=20,
                outline=PALETTE["card_border"],
                width=2,
            )
            continue

        draw_shadow_card(
            canvas,
            (x0, card_top, x1, card_bottom),
            radius=22,
            fill=PALETTE["card_bg"],
            outline=tone["accent"],
            outline_width=3,
        )
        draw = ImageDraw.Draw(canvas)

        # Header band
        draw.rounded_rectangle([x0, card_top, x1, card_top + 64], radius=20, fill=tone["soft"])
        draw.rectangle([x0, card_top + 40, x1, card_top + 64], fill=tone["soft"])
        step_label = str(node.get("step", f"STEP 0{i + 1}")).strip()
        draw.text((x0 + 26, card_top + 18), step_label, font=step_font, fill=tone["text"])

        inner_x = x0 + 26
        inner_w = card_w - 52
        cy = card_top + 92

        ntitle = str(node.get("title", "")).strip()
        for line in wrap_text(draw, ntitle, node_title_font, inner_w, max_lines=3):
            bbox = draw.textbbox((0, 0), line, font=node_title_font)
            draw.text((inner_x, cy - bbox[1]), line, font=node_title_font, fill=PALETTE["navy"])
            cy += (bbox[3] - bbox[1]) + 12

        ndesc = str(node.get("detail", "")).strip()
        if ndesc:
            cy += 16
            for line in wrap_text(draw, ndesc, node_body_font, inner_w, max_lines=5):
                if cy > card_bottom - 108:
                    break
                bbox = draw.textbbox((0, 0), line, font=node_body_font)
                draw.text((inner_x, cy - bbox[1]), line, font=node_body_font, fill=PALETTE["muted"])
                cy += (bbox[3] - bbox[1]) + 10

        metric = str(node.get("metric", "")).strip()
        if metric:
            draw.rounded_rectangle(
                [inner_x, card_bottom - 86, x1 - 26, card_bottom - 24],
                radius=14,
                fill=tone["accent"],
            )
            mb = draw.textbbox((0, 0), metric, font=metric_font)
            mw, mh = mb[2] - mb[0], mb[3] - mb[1]
            draw.text(
                (inner_x + (inner_w - mw) // 2 - mb[0], card_bottom - 86 + (62 - mh) // 2 - mb[1]),
                metric,
                font=metric_font,
                fill=PALETTE["white"],
            )

    return canvas


# ---------------------------------------------------------------------------
# 5. 3-Scenario What-If Matrix (Ideal for #3 & Act 5 Outlook)
# ---------------------------------------------------------------------------
def render_scenario_matrix_frame(
    visual: Dict[str, Any],
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 1.0,
    chapter_label: str = "",
) -> Image.Image:
    w, h = size
    kicker = str(visual.get("kicker", "SCENARIO MATRIX · 三劇本沙盤推演")).strip()
    canvas = create_editorial_canvas(size, variant="paper", kicker=kicker, chapter_label=chapter_label)
    draw = ImageDraw.Draw(canvas)

    margin_x = int(w * 0.055)
    title = str(visual.get("title", "三情境影響沙盤推演")).strip()
    subtitle = str(visual.get("subtitle", "")).strip()
    title_font = load_font("serif_bold", max(38, int(h * 0.045)))
    sub_font = load_font("sans", max(22, int(h * 0.024)))
    draw.text((margin_x, int(h * 0.105)), title, font=title_font, fill=PALETTE["navy"])
    if subtitle:
        draw.text((margin_x, int(h * 0.168)), subtitle, font=sub_font, fill=PALETTE["muted"])

    scenarios = visual.get("scenarios", [])[:3]
    n = len(scenarios)
    if n < 2:
        return canvas

    gap = 32
    card_w = ((w - margin_x * 2) - gap * (n - 1)) // n
    card_top = int(h * 0.235)
    card_bottom = int(h * 0.83)

    default_tones = ["green", "gold", "red"]
    name_font = load_font("sans_bold", max(22, int(h * 0.0235)))
    prob_font = load_font("sans_bold", max(18, int(h * 0.0195)))
    cond_font = load_font("sans", max(20, int(h * 0.022)))
    key_font = load_font("sans_bold", max(19, int(h * 0.020)))
    val_font = load_font("sans_bold", max(22, int(h * 0.024)))

    for i, sc in enumerate(scenarios):
        threshold = (i / max(1, n)) * 0.65
        if progress < threshold:
            continue

        tone_key = str(sc.get("tone", default_tones[i % len(default_tones)])).lower()
        tone = TONE_COLORS.get(tone_key, TONE_COLORS["gold"])
        x0 = margin_x + i * (card_w + gap)
        x1 = x0 + card_w

        draw_shadow_card(
            canvas,
            (x0, card_top, x1, card_bottom),
            radius=22,
            fill=PALETTE["card_bg"],
            outline=tone["accent"],
            outline_width=3,
        )
        draw = ImageDraw.Draw(canvas)

        # Colored top banner
        draw.rounded_rectangle([x0, card_top, x1, card_top + 88], radius=20, fill=tone["accent"])
        draw.rectangle([x0, card_top + 54, x1, card_top + 88], fill=tone["accent"])

        sc_name = str(sc.get("name", f"劇本 {i + 1}")).strip()
        draw.text((x0 + 24, card_top + 28), sc_name, font=name_font, fill=PALETTE["white"])

        prob = str(sc.get("probability", "")).strip()
        if prob:
            pb = draw.textbbox((0, 0), prob, font=prob_font)
            pw = (pb[2] - pb[0]) + 24
            draw_badge(
                draw,
                (x1 - 20 - pw, card_top + 25),
                prob,
                prob_font,
                bg_color=(255, 255, 255),
                text_color=tone["text"],
                pad_x=12,
                pad_y=6,
            )

        inner_x = x0 + 28
        inner_w = card_w - 56
        cy = card_top + 112

        trigger = str(sc.get("trigger", "")).strip()
        if trigger:
            for line in wrap_text(draw, trigger, cond_font, inner_w, max_lines=3):
                bbox = draw.textbbox((0, 0), line, font=cond_font)
                draw.text((inner_x, cy - bbox[1]), line, font=cond_font, fill=PALETTE["ink"])
                cy += (bbox[3] - bbox[1]) + 8
            cy += 16
            draw.line([(inner_x, cy), (x1 - 28, cy)], fill=PALETTE["card_border"], width=2)
            cy += 22

        impacts = sc.get("impacts", [])[:4]
        for item in impacts:
            if cy > card_bottom - 88:
                break
            label = str(item.get("label", "")).strip()
            value = str(item.get("value", "")).strip()
            draw.rounded_rectangle(
                [inner_x, cy, x1 - 28, cy + 78],
                radius=12,
                fill=tone["soft"],
            )
            draw.text((inner_x + 18, cy + 12), label, font=key_font, fill=PALETTE["muted"])
            draw.text((inner_x + 18, cy + 40), value, font=val_font, fill=tone["text"])
            cy += 92

    return canvas


# ---------------------------------------------------------------------------
# 6. Portrait Split-Screen (Natively Reuses 9:16 Portraits from assets_library/people/!)
# ---------------------------------------------------------------------------
def render_portrait_split_frame(
    visual: Dict[str, Any],
    portrait_image: Image.Image,
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 1.0,
    chapter_label: str = "",
) -> Image.Image:
    w, h = size
    kicker = str(visual.get("kicker", "KEY FIGURE · 核心人物焦點")).strip()
    canvas = create_editorial_canvas(size, variant="paper", kicker=kicker, chapter_label=chapter_label)

    margin_x = int(w * 0.055)
    frame_x0 = margin_x
    frame_y0 = int(h * 0.115)
    frame_w = int(w * 0.345)
    frame_h = int(h * 0.725)
    frame_x1 = frame_x0 + frame_w
    frame_y1 = frame_y0 + frame_h

    # Matte shadow frame for portrait
    draw_shadow_card(
        canvas,
        (frame_x0, frame_y0, frame_x1, frame_y1),
        radius=20,
        fill=PALETTE["card_bg"],
        outline=PALETTE["navy"],
        outline_width=3,
    )

    inner_pad = 14
    pw = frame_w - inner_pad * 2
    ph = frame_h - inner_pad * 2
    zoom = 1.0 + 0.045 * ease_in_out_cubic(progress)
    cropped = _crop_with_zoom(portrait_image, (pw, ph), zoom=zoom, focus_y=float(visual.get("focus_y", 0.28)))
    canvas.paste(cropped, (frame_x0 + inner_pad, frame_y0 + inner_pad))

    # Right 56% editorial profile, quote & animated bullet takeaways
    draw = ImageDraw.Draw(canvas)
    rx = frame_x1 + int(w * 0.045)
    rw = (w - margin_x) - rx
    cy = frame_y0 + 12

    role = str(visual.get("role", "")).strip()
    tone_key = str(visual.get("tone", "gold")).lower()
    tone = TONE_COLORS.get(tone_key, TONE_COLORS["gold"])
    if role:
        role_font = load_font("sans_bold", max(20, int(h * 0.022)))
        _, bh = draw_badge(draw, (rx, cy), role, role_font, bg_color=tone["accent"], pad_x=18, pad_y=8)
        cy += bh + 20

    name = str(visual.get("name", "")).strip()
    if name:
        name_font = load_font("serif_bold", max(44, int(h * 0.054)))
        bbox = draw.textbbox((0, 0), name, font=name_font)
        draw.text((rx, cy - bbox[1]), name, font=name_font, fill=PALETTE["navy"])
        cy += (bbox[3] - bbox[1]) + 24

    quote = str(visual.get("quote", "")).strip()
    if quote:
        quote_font = load_font("serif_bold", max(28, int(h * 0.032)))
        q_lines = wrap_text(draw, f"「{quote}」", quote_font, rw - 40, max_lines=3)
        q_box_h = len(q_lines) * 46 + 34
        draw.rounded_rectangle([rx, cy, rx + rw, cy + q_box_h], radius=14, fill=tone["soft"])
        draw.rounded_rectangle([rx, cy, rx + 10, cy + q_box_h], radius=5, fill=tone["accent"])
        qy = cy + 16
        for line in q_lines:
            bbox = draw.textbbox((0, 0), line, font=quote_font)
            draw.text((rx + 28, qy - bbox[1]), line, font=quote_font, fill=PALETTE["navy"])
            qy += 46
        cy += q_box_h + 28

    bullets = visual.get("bullets", [])[:4]
    bullet_font = load_font("sans_bold", max(23, int(h * 0.025)))
    for i, bullet in enumerate(bullets):
        threshold = 0.15 + (i / max(1, len(bullets))) * 0.55
        if progress < threshold:
            continue
        if cy > frame_y1 - 48:
            break
        draw.ellipse([rx, cy + 10, rx + 14, cy + 24], fill=tone["accent"])
        b_lines = wrap_text(draw, str(bullet), bullet_font, rw - 32, max_lines=2)
        for line in b_lines:
            bbox = draw.textbbox((0, 0), line, font=bullet_font)
            draw.text((rx + 28, cy - bbox[1]), line, font=bullet_font, fill=PALETTE["ink"])
            cy += (bbox[3] - bbox[1]) + 10
        cy += 14

    return canvas


# ---------------------------------------------------------------------------
# 7. Full-Bleed 16:9 Editorial Illustration with Smooth Sub-Pixel Ken Burns
# ---------------------------------------------------------------------------
def _crop_with_zoom(
    image: Image.Image,
    target_size: Tuple[int, int],
    zoom: float = 1.0,
    focus_x: float = 0.5,
    focus_y: float = 0.45,
) -> Image.Image:
    """Silky sub-pixel anti-aliased cover crop + smooth zoom using C-accelerated Pillow AFFINE."""
    tw, th = target_size
    sw, sh = image.size
    base_scale = max(tw / sw, th / sh) * max(1.0, float(zoom))

    crop_w = tw / base_scale
    crop_h = th / base_scale
    fx = min(max(float(focus_x), 0.0), 1.0)
    fy = min(max(float(focus_y), 0.0), 1.0)

    x0 = (sw - crop_w) * fx
    y0 = (sh - crop_h) * fy
    inv_scale = 1.0 / base_scale

    return image.transform(
        (tw, th),
        Image.Transform.AFFINE,
        (inv_scale, 0.0, x0, 0.0, inv_scale, y0),
        resample=Image.Resampling.BILINEAR,
    )


def _build_ken_burns_static_overlay(
    size: Tuple[int, int],
    callout_overlay: Image.Image | None = None,
    caption: str = "",
) -> Image.Image:
    """Pre-bake bottom subtitle gradient scrim + callout pill + caption badge ONCE per clip."""
    w, h = size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    # Subtle bottom gradient scrim for razor-sharp 16:9 subtitles
    scrim_h = int(h * 0.20)
    alpha_ramp = np.linspace(0, 148, scrim_h, dtype=np.uint8)[:, None]
    alpha_band = np.repeat(alpha_ramp, w, axis=1)
    scrim_rgba = np.zeros((scrim_h, w, 4), dtype=np.uint8)
    scrim_rgba[:, :, 3] = alpha_band
    overlay.paste(Image.fromarray(scrim_rgba, mode="RGBA"), (0, h - scrim_h))

    if callout_overlay is not None:
        overlay = Image.alpha_composite(overlay, callout_overlay)

    if caption:
        draw = ImageDraw.Draw(overlay)
        cap_font = load_font("sans_bold", max(18, int(h * 0.020)))
        draw_badge(
            draw,
            (int(w * 0.045), int(h * 0.055)),
            caption,
            cap_font,
            bg_color=(20, 28, 44, 224),
            text_color=(235, 240, 248, 255),
            pad_x=18,
            pad_y=9,
            radius=10,
        )
    return overlay


def render_ken_burns_frame(
    source_image: Image.Image,
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 0.5,
    zoom_in: bool = True,
    max_zoom: float = 1.07,
    focus_y: float = 0.45,
    callout_overlay: Image.Image | None = None,
    caption: str = "",
    prebaked_overlay: Image.Image | None = None,
) -> Image.Image:
    p = min(max(float(progress), 0.0), 1.0)
    zoom = (1.0 + (max_zoom - 1.0) * p) if zoom_in else (max_zoom - (max_zoom - 1.0) * p)
    frame = _crop_with_zoom(source_image, size, zoom=zoom, focus_y=focus_y)

    overlay = (
        prebaked_overlay
        if prebaked_overlay is not None
        else _build_ken_burns_static_overlay(size, callout_overlay=callout_overlay, caption=caption)
    )
    frame.paste(overlay, (0, 0), overlay)
    return frame


# ---------------------------------------------------------------------------
# Unified Scene Entry Points (Preview Frame + Raw RGB24 Video Frame Stream)
# ---------------------------------------------------------------------------
def render_segment_preview_frame(
    segment: Dict[str, Any],
    resolved_image_path: Path | None = None,
    size: Tuple[int, int] = (1920, 1080),
) -> Image.Image:
    """Render a representative completed state (progress=0.92) for storyboard inspection."""
    visual = segment["visual"]
    vtype = visual["type"]
    chapter_label = str(segment.get("chapter", "")).strip()

    if vtype == "chapter_card":
        return render_chapter_card_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
    if vtype == "newspaper_highlight":
        return render_newspaper_highlight_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
    if vtype == "timeline":
        return render_timeline_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
    if vtype == "data_chart":
        return render_data_chart_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
    if vtype == "causal_flow":
        return render_causal_flow_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
    if vtype == "macro_chalkboard":
        return render_macro_chalkboard_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
    if vtype == "scenario_matrix":
        return render_scenario_matrix_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
    if vtype == "portrait_split":
        if resolved_image_path is None:
            raise FileNotFoundError(f"Missing portrait image for segment {segment.get('id')}")
        with Image.open(resolved_image_path) as img:
            portrait = img.convert("RGB")
        return render_portrait_split_frame(
            visual, portrait, size=size, progress=1.0, chapter_label=chapter_label
        )
    if vtype == "image_ken_burns":
        if resolved_image_path is None:
            raise FileNotFoundError(f"Missing hero image for segment {segment.get('id')}")
        with Image.open(resolved_image_path) as img:
            hero = img.convert("RGB")
        callout = segment.get("callout")
        overlay = (
            draw_callout_overlay(
                size,
                value=callout.get("value", ""),
                label=callout.get("label"),
                tone=callout.get("tone", "gold"),
            )
            if callout
            else None
        )
        return render_ken_burns_frame(
            hero,
            size=size,
            progress=0.5,
            zoom_in=(segment.get("index", 1) % 2 == 1),
            focus_y=float(visual.get("focus_y", 0.45)),
            callout_overlay=overlay,
            caption=str(visual.get("caption", "")).strip(),
        )
    raise ValueError(f"Unsupported visual type: {vtype!r}")


def build_ken_burns_overlay(
    segment: Dict[str, Any],
    size: Tuple[int, int] = (1920, 1080),
) -> Image.Image:
    """Build the single static RGBA overlay (scrim + callout + caption) for FFmpeg zoompan compositing."""
    visual = segment["visual"]
    callout = segment.get("callout")
    callout_overlay = (
        draw_callout_overlay(
            size,
            value=callout.get("value", ""),
            label=callout.get("label"),
            tone=callout.get("tone", "gold"),
        )
        if callout
        else None
    )
    return _build_ken_burns_static_overlay(
        size,
        callout_overlay=callout_overlay,
        caption=str(visual.get("caption", "")).strip(),
    )


def build_segment_xfade_stages(
    segment: Dict[str, Any],
    duration: float,
    size: Tuple[int, int] = (1920, 1080),
    resolved_image_path: Path | None = None,
) -> tuple[list[tuple[Image.Image, float]], str, float]:
    """
    Build compact high-res stage PNGs + true 30fps FFmpeg xfade transition spec:
    Returns ([(PIL_RGB, stage_visible_seconds), ...], xfade_transition_name, xfade_duration_seconds).
    Eliminates low-fps stepping/stutter completely — every reveal runs at silky native 30fps!
    """
    visual = segment["visual"]
    vtype = visual["type"]
    chapter_label = str(segment.get("chapter", "")).strip()
    safe_dur = max(0.8, float(duration))

    if vtype == "chapter_card":
        xf_dur = min(0.65, safe_dur * 0.35)
        img_start = render_chapter_card_frame(visual, size=size, progress=0.0, chapter_label=chapter_label)
        img_end = render_chapter_card_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
        return [(img_start, 0.15 + xf_dur), (img_end, max(0.3, safe_dur - 0.15))], "wiperight", xf_dur

    if vtype == "newspaper_highlight":
        xf_dur = min(1.5, safe_dur * 0.25)
        img_clean = render_newspaper_highlight_frame(visual, size=size, progress=0.0, chapter_label=chapter_label)
        img_full = render_newspaper_highlight_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
        lead = min(0.35, safe_dur * 0.08)
        return [(img_clean, lead + xf_dur), (img_full, max(0.5, safe_dur - lead))], "wiperight", xf_dur

    if vtype == "data_chart":
        chart_type = str(visual.get("chart_type", "line")).strip().lower()
        transition = "wipeup" if chart_type == "bar" else "wiperight"
        xf_dur = min(1.25, safe_dur * 0.22)
        img_axes = render_data_chart_frame(visual, size=size, progress=0.0, chapter_label=chapter_label)
        img_full = render_data_chart_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
        lead = min(0.25, safe_dur * 0.06)
        return [(img_axes, lead + xf_dur), (img_full, max(0.5, safe_dur - lead))], transition, xf_dur

    if vtype == "timeline":
        events = visual.get("events", [])[:5]
        n = max(2, len(events))
        xf_dur = min(0.45, safe_dur / (n * 3.0))
        reveal_span = safe_dur * 0.68
        step_dur = reveal_span / n
        stages: list[tuple[Image.Image, float]] = []
        for i in range(n):
            p = (i + 0.05) / float(n) * 0.75 if i < n - 1 else 1.0
            img = render_timeline_frame(visual, size=size, progress=p, chapter_label=chapter_label)
            dur_i = (step_dur + xf_dur) if i < n - 1 else max(0.5, safe_dur - step_dur * (n - 1))
            stages.append((img, dur_i))
        return stages, "wiperight", xf_dur

    if vtype == "macro_chalkboard":
        items = visual.get("steps") or visual.get("nodes") or []
        n = max(2, min(4, len(items)))
        has_takeaway = bool(str(visual.get("takeaway") or visual.get("note") or "").strip())
        total_stages = n + (1 if has_takeaway else 0)
        xf_dur = min(0.45, safe_dur / (total_stages * 3.0))
        reveal_span = safe_dur * 0.68
        step_dur = reveal_span / total_stages
        stages = []
        for i in range(n):
            p = ((i + 0.08) / float(n)) * 0.72 if (i < n - 1 or has_takeaway) else 1.0
            img = render_macro_chalkboard_frame(visual, size=size, progress=p, chapter_label=chapter_label)
            is_last = (i == n - 1) and not has_takeaway
            dur_i = max(0.5, safe_dur - step_dur * (total_stages - 1)) if is_last else (step_dur + xf_dur)
            stages.append((img, dur_i))
        if has_takeaway:
            img_final = render_macro_chalkboard_frame(visual, size=size, progress=1.0, chapter_label=chapter_label)
            stages.append((img_final, max(0.5, safe_dur - step_dur * (total_stages - 1))))
        return stages, "wiperight", xf_dur

    if vtype in ("causal_flow", "scenario_matrix"):
        render_fn = render_causal_flow_frame if vtype == "causal_flow" else render_scenario_matrix_frame
        items = visual.get("nodes", []) if vtype == "causal_flow" else visual.get("scenarios", [])
        n = max(2, min(4, len(items)))
        xf_dur = min(0.40, safe_dur / (n * 3.0))
        reveal_span = safe_dur * 0.62
        step_dur = reveal_span / n
        stages = []
        for i in range(n):
            p = ((i + 0.08) / float(n)) * 0.72 if i < n - 1 else 1.0
            img = render_fn(visual, size=size, progress=p, chapter_label=chapter_label)
            dur_i = (step_dur + xf_dur) if i < n - 1 else max(0.5, safe_dur - step_dur * (n - 1))
            stages.append((img, dur_i))
        return stages, "fade", xf_dur

    if vtype == "portrait_split":
        if resolved_image_path is None:
            raise FileNotFoundError(f"Missing portrait for segment {segment.get('id')}")
        with Image.open(resolved_image_path) as raw:
            portrait = raw.convert("RGB")
        bullets = visual.get("bullets", [])[:4]
        n = max(2, len(bullets) + 1)
        xf_dur = min(0.35, safe_dur / (n * 3.0))
        reveal_span = safe_dur * 0.58
        step_dur = reveal_span / n
        stages = []
        for i in range(n):
            p = (i / float(max(1, n - 1))) if n > 1 else 1.0
            img = render_portrait_split_frame(
                visual, portrait, size=size, progress=p, chapter_label=chapter_label
            )
            dur_i = (step_dur + xf_dur) if i < n - 1 else max(0.5, safe_dur - step_dur * (n - 1))
            stages.append((img, dur_i))
        return stages, "fade", xf_dur

    raise ValueError(f"Xfade stage builder not applicable for visual type: {vtype!r}")


def build_segment_keyframes(
    segment: Dict[str, Any],
    duration: float,
    size: Tuple[int, int] = (1920, 1080),
    resolved_image_path: Path | None = None,
) -> list[tuple[Image.Image, float]]:
    """
    Build a compact list of (PIL RGB keyframe, hold_duration_seconds) pairs for ultra-fast
    FFmpeg image-concat clip encoding (eliminates 2GB+ Python rawvideo piping).
    """
    visual = segment["visual"]
    vtype = visual["type"]
    chapter_label = str(segment.get("chapter", "")).strip()
    safe_dur = max(0.2, float(duration))

    if vtype == "chapter_card":
        anim_dur = min(safe_dur * 0.45, 1.0)
        steps = 10
        dt = anim_dur / steps
        frames = [
            (
                render_chapter_card_frame(
                    visual, size=size, progress=i / float(steps), chapter_label=chapter_label
                ),
                dt,
            )
            for i in range(steps)
        ]
        hold = max(0.05, safe_dur - anim_dur)
        frames.append(
            (render_chapter_card_frame(visual, size=size, progress=1.0, chapter_label=chapter_label), hold)
        )
        return frames

    if vtype == "newspaper_highlight":
        anim_dur = min(safe_dur * 0.65, 2.4)
        steps = 18
        dt = anim_dur / steps
        frames = [
            (
                render_newspaper_highlight_frame(
                    visual, size=size, progress=i / float(steps), chapter_label=chapter_label
                ),
                dt,
            )
            for i in range(steps)
        ]
        hold = max(0.05, safe_dur - anim_dur)
        frames.append(
            (
                render_newspaper_highlight_frame(
                    visual, size=size, progress=1.0, chapter_label=chapter_label
                ),
                hold,
            )
        )
        return frames

    if vtype == "data_chart":
        anim_dur = min(safe_dur * 0.55, 2.2)
        steps = 14
        dt = anim_dur / steps
        frames = [
            (
                render_data_chart_frame(
                    visual, size=size, progress=i / float(steps), chapter_label=chapter_label
                ),
                dt,
            )
            for i in range(steps)
        ]
        hold = max(0.05, safe_dur - anim_dur)
        frames.append(
            (render_data_chart_frame(visual, size=size, progress=1.0, chapter_label=chapter_label), hold)
        )
        return frames

    if vtype == "timeline":
        anim_dur = min(safe_dur * 0.72, 4.0)
        steps = 12
        dt = anim_dur / steps
        frames = [
            (
                render_timeline_frame(
                    visual, size=size, progress=i / float(steps), chapter_label=chapter_label
                ),
                dt,
            )
            for i in range(steps)
        ]
        hold = max(0.05, safe_dur - anim_dur)
        frames.append(
            (render_timeline_frame(visual, size=size, progress=1.0, chapter_label=chapter_label), hold)
        )
        return frames

    if vtype in ("causal_flow", "macro_chalkboard", "scenario_matrix"):
        render_fn = {
            "causal_flow": render_causal_flow_frame,
            "macro_chalkboard": render_macro_chalkboard_frame,
            "scenario_matrix": render_scenario_matrix_frame,
        }[vtype]
        items = (
            (visual.get("steps") or visual.get("nodes") or [])
            if vtype == "macro_chalkboard"
            else (visual.get("nodes", []) if vtype == "causal_flow" else visual.get("scenarios", []))
        )
        n = max(2, min(4, len(items)))
        reveal_dur = safe_dur * 0.68
        step_dur = reveal_dur / n
        frames = []
        for i in range(n):
            p = ((i + 0.05) / n) * 0.75
            frames.append((render_fn(visual, size=size, progress=p, chapter_label=chapter_label), step_dur))
        hold = max(0.05, safe_dur - reveal_dur)
        frames.append((render_fn(visual, size=size, progress=1.0, chapter_label=chapter_label), hold))
        return frames

    if vtype == "portrait_split":
        if resolved_image_path is None:
            raise FileNotFoundError(f"Missing portrait for segment {segment.get('id')}")
        with Image.open(resolved_image_path) as raw:
            portrait = raw.convert("RGB")
        bullets = visual.get("bullets", [])[:4]
        n_stages = max(1, len(bullets) + 1)
        reveal_dur = safe_dur * 0.70
        step_dur = reveal_dur / n_stages
        frames = []
        for i in range(n_stages):
            p = i / float(max(1, n_stages))
            frames.append(
                (
                    render_portrait_split_frame(
                        visual, portrait, size=size, progress=p, chapter_label=chapter_label
                    ),
                    step_dur,
                )
            )
        hold = max(0.05, safe_dur - reveal_dur)
        frames.append(
            (
                render_portrait_split_frame(
                    visual, portrait, size=size, progress=1.0, chapter_label=chapter_label
                ),
                hold,
            )
        )
        return frames

    raise ValueError(f"Keyframe builder not applicable for visual type: {vtype!r}")


def iter_segment_rgb_frames(
    segment: Dict[str, Any],
    duration: float,
    fps: int = 30,
    size: Tuple[int, int] = (1920, 1080),
    resolved_image_path: Path | None = None,
) -> Iterator[bytes]:
    """
    Yield exact raw RGB24 bytes for every frame of a segment clip.
    Uses keyframe/hold caching on programmatic graphics so 15-second clips render in ~1-3 seconds!
    """
    total_frames = max(1, int(round(duration * fps)))
    visual = segment["visual"]
    vtype = visual["type"]
    chapter_label = str(segment.get("chapter", "")).strip()

    if vtype == "image_ken_burns":
        if resolved_image_path is None:
            raise FileNotFoundError(f"Missing image for segment {segment.get('id')}")
        with Image.open(resolved_image_path) as raw:
            hero = raw.convert("RGB")
        callout = segment.get("callout")
        overlay = (
            draw_callout_overlay(
                size,
                value=callout.get("value", ""),
                label=callout.get("label"),
                tone=callout.get("tone", "gold"),
            )
            if callout
            else None
        )
        zoom_in = segment.get("index", 1) % 2 == 1
        max_zoom = float(visual.get("max_zoom", 1.07))
        focus_y = float(visual.get("focus_y", 0.45))
        caption = str(visual.get("caption", "")).strip()
        prebaked_overlay = _build_ken_burns_static_overlay(size, callout_overlay=overlay, caption=caption)

        for frame_idx in range(total_frames):
            progress = frame_idx / max(1, total_frames - 1)
            img = render_ken_burns_frame(
                hero,
                size=size,
                progress=progress,
                zoom_in=zoom_in,
                max_zoom=max_zoom,
                focus_y=focus_y,
                prebaked_overlay=prebaked_overlay,
            )
            yield img.tobytes()
        return

    if vtype == "portrait_split":
        if resolved_image_path is None:
            raise FileNotFoundError(f"Missing portrait for segment {segment.get('id')}")
        with Image.open(resolved_image_path) as raw:
            portrait = raw.convert("RGB")
        w, h = size
        margin_x = int(w * 0.055)
        frame_x0 = margin_x
        frame_y0 = int(h * 0.115)
        frame_w = int(w * 0.345)
        frame_h = int(h * 0.725)
        inner_pad = 14
        pw = frame_w - inner_pad * 2
        ph = frame_h - inner_pad * 2
        paste_pos = (frame_x0 + inner_pad, frame_y0 + inner_pad)
        focus_y = float(visual.get("focus_y", 0.28))

        # Pre-render the static editorial background stages ONCE (only 1 + len(bullets) backgrounds!)
        n_bullets = len(visual.get("bullets", [])[:4])
        stage_thresholds = [0.0] + [0.15 + (i / max(1, n_bullets)) * 0.55 for i in range(n_bullets)]
        stage_backgrounds: dict[int, Image.Image] = {}

        for frame_idx in range(total_frames):
            progress = frame_idx / max(1, total_frames - 1)
            stage_idx = 0
            for idx, thresh in enumerate(stage_thresholds):
                if progress >= thresh:
                    stage_idx = idx
            if stage_idx not in stage_backgrounds:
                stage_backgrounds[stage_idx] = render_portrait_split_frame(
                    visual, portrait, size=size, progress=progress, chapter_label=chapter_label
                )
            frame = stage_backgrounds[stage_idx].copy()
            zoom = 1.0 + 0.045 * ease_in_out_cubic(progress)
            cropped = _crop_with_zoom(portrait, (pw, ph), zoom=zoom, focus_y=focus_y)
            frame.paste(cropped, paste_pos)
            yield frame.tobytes()
        return

    # Programmatic scenes: animate smoothly during active reveal, then hold cached RGB bytes!
    if vtype == "chapter_card":
        anim_seconds = min(duration, 1.2)
        anim_frames = max(1, int(round(anim_seconds * fps)))
        cached_final: bytes | None = None
        last_bytes: bytes | None = None
        for frame_idx in range(total_frames):
            if frame_idx < anim_frames:
                if last_bytes is None or frame_idx % 2 == 0 or frame_idx == anim_frames - 1:
                    p = frame_idx / max(1, anim_frames - 1)
                    last_bytes = render_chapter_card_frame(
                        visual, size=size, progress=p, chapter_label=chapter_label
                    ).tobytes()
                yield last_bytes
            else:
                if cached_final is None:
                    cached_final = render_chapter_card_frame(
                        visual, size=size, progress=1.0, chapter_label=chapter_label
                    ).tobytes()
                yield cached_final
        return

    if vtype == "newspaper_highlight":
        anim_seconds = min(duration * 0.72, 2.8)
        anim_frames = max(1, int(round(anim_seconds * fps)))
        cached_final = None
        last_bytes = None
        for frame_idx in range(total_frames):
            if frame_idx < anim_frames:
                if last_bytes is None or frame_idx % 2 == 0 or frame_idx == anim_frames - 1:
                    p = frame_idx / max(1, anim_frames - 1)
                    last_bytes = render_newspaper_highlight_frame(
                        visual, size=size, progress=p, chapter_label=chapter_label
                    ).tobytes()
                yield last_bytes
            else:
                if cached_final is None:
                    cached_final = render_newspaper_highlight_frame(
                        visual, size=size, progress=1.0, chapter_label=chapter_label
                    ).tobytes()
                yield cached_final
        return

    if vtype == "data_chart":
        # Render animated plot at ~15Hz (step=2 frames at 30fps) during reveal for silky 2x speed, then hold!
        anim_seconds = min(duration * 0.65, 2.8)
        anim_frames = max(1, int(round(anim_seconds * fps)))
        last_bytes: bytes | None = None
        cached_final = None
        for frame_idx in range(total_frames):
            if frame_idx < anim_frames:
                if last_bytes is None or frame_idx % 2 == 0 or frame_idx == anim_frames - 1:
                    p = frame_idx / max(1, anim_frames - 1)
                    last_bytes = render_data_chart_frame(
                        visual, size=size, progress=p, chapter_label=chapter_label
                    ).tobytes()
                yield last_bytes
            else:
                if cached_final is None:
                    cached_final = render_data_chart_frame(
                        visual, size=size, progress=1.0, chapter_label=chapter_label
                    ).tobytes()
                yield cached_final
        return

    # Discrete step-reveal scenes (timeline, causal_flow, scenario_matrix):
    # Pre-quantize progress into smooth milestones so static holds reuse identical bytes instantaneously!
    render_fn = {
        "timeline": render_timeline_frame,
        "causal_flow": render_causal_flow_frame,
        "macro_chalkboard": render_macro_chalkboard_frame,
        "scenario_matrix": render_scenario_matrix_frame,
    }[vtype]

    # Sample at 15 discrete progress steps during the first 78% of duration, then hold 1.0
    reveal_frames = max(1, int(round(total_frames * 0.78)))
    last_bucket = -1
    last_bytes = None
    cached_final = None
    for frame_idx in range(total_frames):
        if frame_idx >= reveal_frames:
            if cached_final is None:
                cached_final = render_fn(visual, size=size, progress=1.0, chapter_label=chapter_label).tobytes()
            yield cached_final
        else:
            p = frame_idx / max(1, reveal_frames - 1)
            bucket = int(round(p * 24))
            if bucket != last_bucket or last_bytes is None:
                last_bucket = bucket
                last_bytes = render_fn(
                    visual, size=size, progress=bucket / 24.0, chapter_label=chapter_label
                ).tobytes()
            yield last_bytes
