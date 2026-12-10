"""High-DPI Traditional Chinese financial chart renderer (Matplotlib -> PIL) with animated reveal."""
from __future__ import annotations

from io import BytesIO
from typing import Any, Dict, Tuple

import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["axes.unicode_minus"] = False

from matplotlib import font_manager
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw

from src.graphics.theme import (
    PALETTE,
    TONE_COLORS,
    create_editorial_canvas,
    draw_badge,
    draw_shadow_card,
    ease_out_cubic,
    get_matplotlib_font_path,
    load_font,
    wrap_text,
)


def _rgb_norm(rgb: Tuple[int, int, int]) -> Tuple[float, float, float]:
    return (rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)


def _get_font_prop(size: float) -> font_manager.FontProperties:
    path = get_matplotlib_font_path()
    if path:
        return font_manager.FontProperties(fname=path, size=size)
    return font_manager.FontProperties(size=size)


def _render_matplotlib_plot(
    visual: Dict[str, Any],
    plot_size: Tuple[int, int],
    progress: float = 1.0,
) -> Image.Image:
    """Render a crisp editorial bar/line/area chart onto a transparent/card-matched PIL image."""
    plot_w, plot_h = plot_size
    dpi = 120
    fig_w = plot_w / dpi
    fig_h = plot_h / dpi

    chart_type = str(visual.get("chart_type", "line")).strip().lower()
    labels = [str(x) for x in visual.get("labels", [])]
    series_list = visual.get("series", [])
    unit = str(visual.get("unit", "")).strip()
    highlight_idx = visual.get("highlight_index")
    ref_line = visual.get("reference_line")

    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=dpi)
    card_hex = "#FFFDF8"
    fig.patch.set_facecolor(card_hex)
    ax.set_facecolor(card_hex)

    fp_tick = _get_font_prop(14)
    fp_val = _get_font_prop(14)
    fp_legend = _get_font_prop(14)

    x = np.arange(len(labels), dtype=float)
    default_tones = ["blue", "gold", "red", "green"]

    # Determine consistent Y-axis limits across all animation frames so axes never jump
    all_vals: list[float] = []
    for s in series_list:
        for v in s.get("values", []):
            try:
                all_vals.append(float(v))
            except (TypeError, ValueError):
                pass
    if ref_line and isinstance(ref_line, dict) and ref_line.get("value") is not None:
        try:
            all_vals.append(float(ref_line["value"]))
        except (TypeError, ValueError):
            pass

    if not all_vals:
        all_vals = [0.0, 1.0]

    min_v = min(all_vals)
    max_v = max(all_vals)
    span = max(max_v - min_v, 1.0)
    if chart_type == "bar" and min_v >= 0:
        y_min = 0.0
        y_max = max_v + span * 0.22
    else:
        y_min = min_v - span * 0.16
        y_max = max_v + span * 0.22

    ax.set_ylim(y_min, y_max)
    ax.set_xlim(-0.55, max(0.55, len(labels) - 0.45))

    # Subtle horizontal editorial gridlines
    ax.yaxis.grid(True, linestyle="--", linewidth=1.0, color="#DDD5C7", zorder=0)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#C5BAA7")
    ax.spines["bottom"].set_color("#8E96A4")
    ax.spines["bottom"].set_linewidth(1.5)

    p = ease_out_cubic(progress)

    if ref_line and isinstance(ref_line, dict) and ref_line.get("value") is not None:
        rv = float(ref_line["value"])
        rlabel = str(ref_line.get("label", "")).strip()
        ax.axhline(rv, color=_rgb_norm(PALETTE["red"]), linestyle="--", linewidth=2.0, alpha=0.82, zorder=2)
        if rlabel:
            # Place reference label above the bar/point with the most vertical headroom below rv
            best_x = 0.0
            if series_list and series_list[0].get("values"):
                first_vals = [float(v) for v in series_list[0]["values"][: len(labels)]]
                best_x = float(int(np.argmin(first_vals)))
            ax.text(
                best_x,
                rv + span * 0.032,
                rlabel,
                fontproperties=fp_val,
                color=_rgb_norm(PALETTE["red"]),
                ha="center",
                va="bottom",
                fontweight="bold",
                zorder=6,
                bbox=dict(facecolor="#FFFDF8", edgecolor="#E6B8B8", boxstyle="round,pad=0.25", alpha=0.95),
            )

    if progress <= 0.001:
        # Clean empty axes & gridlines for smooth 30fps FFmpeg wipeup/wiperight reveal
        pass
    elif chart_type == "bar":
        n_series = max(1, len(series_list))
        group_width = 0.68
        bar_w = group_width / n_series
        for s_idx, s in enumerate(series_list):
            raw_vals = [float(v) for v in s.get("values", [])[: len(labels)]]
            tone_key = str(s.get("tone", default_tones[s_idx % len(default_tones)])).lower()
            base_color = _rgb_norm(TONE_COLORS.get(tone_key, TONE_COLORS["blue"])["accent"])
            hi_color = _rgb_norm(PALETTE["red"] if tone_key != "red" else PALETTE["gold"])

            offsets = x - group_width / 2 + bar_w * (s_idx + 0.5)
            animated_vals = []
            colors = []
            for i, val in enumerate(raw_vals):
                # Stagger bar growth cleanly left-to-right
                bar_start = (i / max(1, len(raw_vals))) * 0.45
                local_p = ease_out_cubic((progress - bar_start) / max(0.01, 1.0 - bar_start))
                animated_vals.append(val * local_p)
                if highlight_idx is not None and i == int(highlight_idx) and n_series == 1:
                    colors.append(hi_color)
                else:
                    colors.append(base_color)

            bars = ax.bar(offsets, animated_vals, width=bar_w * 0.86, color=colors, zorder=3)
            if progress >= 0.72:
                for bar, val in zip(bars, raw_vals):
                    val_str = _format_value(val, unit)
                    y_pos = val + span * 0.025 if val >= 0 else val - span * 0.055
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        y_pos,
                        val_str,
                        ha="center",
                        va="bottom" if val >= 0 else "top",
                        fontproperties=fp_val,
                        color="#1C2431",
                        fontweight="bold",
                    )
            if s.get("name"):
                bars[0].set_label(str(s["name"]))
    else:
        # Line or Area chart with progressive left-to-right drawing
        max_x_pos = p * max(1, len(labels) - 1)
        for s_idx, s in enumerate(series_list):
            raw_vals = [float(v) for v in s.get("values", [])[: len(labels)]]
            if not raw_vals:
                continue
            tone_key = str(s.get("tone", default_tones[s_idx % len(default_tones)])).lower()
            color = _rgb_norm(TONE_COLORS.get(tone_key, TONE_COLORS["blue"])["accent"])

            # Interpolate partial line up to max_x_pos
            xs_draw: list[float] = []
            ys_draw: list[float] = []
            for i in range(len(raw_vals)):
                if i <= max_x_pos:
                    xs_draw.append(float(i))
                    ys_draw.append(raw_vals[i])
                else:
                    if i > 0 and max_x_pos > i - 1:
                        frac = max_x_pos - (i - 1)
                        xs_draw.append(max_x_pos)
                        ys_draw.append(raw_vals[i - 1] + (raw_vals[i] - raw_vals[i - 1]) * frac)
                    break

            if not xs_draw:
                xs_draw = [0.0]
                ys_draw = [raw_vals[0]]

            ax.plot(
                xs_draw,
                ys_draw,
                color=color,
                linewidth=4.2,
                solid_capstyle="round",
                label=str(s.get("name", "")) if s.get("name") else None,
                zorder=4,
            )
            if chart_type == "area":
                ax.fill_between(xs_draw, y_min, ys_draw, color=color, alpha=0.14, zorder=2)

            # Data point markers for revealed integer indices
            revealed_count = int(np.floor(max_x_pos)) + 1
            rev_x = x[: min(revealed_count, len(raw_vals))]
            rev_y = raw_vals[: min(revealed_count, len(raw_vals))]
            ax.scatter(rev_x, rev_y, color="#FFFDF8", edgecolor=color, s=85, linewidth=3.0, zorder=5)

            # Annotate start, highlight, and latest revealed point cleanly
            if progress >= 0.78:
                indices_to_label = {0, len(raw_vals) - 1}
                if highlight_idx is not None and 0 <= int(highlight_idx) < len(raw_vals):
                    indices_to_label.add(int(highlight_idx))
                for idx in sorted(indices_to_label):
                    if idx < len(raw_vals):
                        ax.text(
                            x[idx],
                            raw_vals[idx] + span * 0.045,
                            _format_value(raw_vals[idx], unit),
                            ha="center",
                            va="bottom",
                            fontproperties=fp_val,
                            color=color if idx == len(raw_vals) - 1 else "#1C2431",
                            fontweight="bold",
                        )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontproperties=fp_tick, color="#2B3548")
    for tick in ax.get_yticklabels():
        tick.set_fontproperties(fp_tick)
        tick.set_color("#5F6B7E")

    if any(s.get("name") for s in series_list) and len(series_list) > 1:
        ax.legend(frameon=False, loc="upper left", prop=fp_legend)

    plt.tight_layout(pad=1.0)
    buf = BytesIO()
    fig.savefig(buf, format="PNG", dpi=dpi, facecolor=card_hex)
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def _format_value(val: float, unit: str) -> str:
    if abs(val - round(val)) < 1e-6:
        num = f"{int(round(val)):,}"
    elif abs(val * 10 - round(val * 10)) < 1e-4:
        num = f"{val:,.1f}"
    else:
        num = f"{val:,.2f}"
    return f"{num}{unit}" if unit else num


def render_data_chart_frame(
    visual: Dict[str, Any],
    size: Tuple[int, int] = (1920, 1080),
    progress: float = 1.0,
    chapter_label: str = "",
) -> Image.Image:
    """Compose a full 1920x1080 editorial chart slide keeping the bottom subtitle zone clean."""
    w, h = size
    kicker = str(visual.get("kicker", "DATA BRIEFING · 關鍵數據")).strip()
    canvas = create_editorial_canvas(size, variant="paper", kicker=kicker, chapter_label=chapter_label)
    draw = ImageDraw.Draw(canvas)

    margin_x = int(w * 0.055)
    title_y = int(h * 0.102)
    title = str(visual.get("title", "")).strip()
    subtitle = str(visual.get("subtitle", "")).strip()
    callout_badge = str(visual.get("highlight_badge", "")).strip()

    title_font = load_font("serif_bold", max(36, int(h * 0.044)))
    sub_font = load_font("sans", max(22, int(h * 0.024)))
    badge_font = load_font("sans_bold", max(22, int(h * 0.025)))

    max_title_w = int(w * 0.68) if callout_badge else int(w * 0.89)
    title_lines = wrap_text(draw, title, title_font, max_title_w, max_lines=2)
    cursor_y = title_y
    for line in title_lines:
        bbox = draw.textbbox((0, 0), line, font=title_font)
        draw.text((margin_x, cursor_y - bbox[1]), line, font=title_font, fill=PALETTE["navy"])
        cursor_y += (bbox[3] - bbox[1]) + 10

    if subtitle:
        bbox = draw.textbbox((0, 0), subtitle, font=sub_font)
        draw.text((margin_x, cursor_y + 2 - bbox[1]), subtitle, font=sub_font, fill=PALETTE["muted"])
        cursor_y += (bbox[3] - bbox[1]) + 14

    if callout_badge and progress >= 0.45:
        tone = str(visual.get("highlight_tone", "gold")).lower()
        tone_rgb = TONE_COLORS.get(tone, TONE_COLORS["gold"])["accent"]
        bbox = draw.textbbox((0, 0), callout_badge, font=badge_font)
        bw = (bbox[2] - bbox[0]) + 40
        draw_badge(
            draw,
            (w - margin_x - bw, title_y + 4),
            callout_badge,
            badge_font,
            bg_color=tone_rgb,
            pad_x=20,
            pad_y=12,
        )

    # Chart card safely above subtitle zone (y <= 84.5%)
    card_top = max(cursor_y + 12, int(h * 0.22))
    card_bottom = int(h * 0.835)
    card_rect = (margin_x, card_top, w - margin_x, card_bottom)
    draw_shadow_card(canvas, card_rect, radius=22)

    inner_pad_x = 34
    inner_pad_top = 24
    source = str(visual.get("source", "")).strip()
    source_reserve = 42 if source else 20

    plot_w = (card_rect[2] - card_rect[0]) - inner_pad_x * 2
    plot_h = (card_rect[3] - card_rect[1]) - inner_pad_top - source_reserve
    plot_img = _render_matplotlib_plot(visual, (max(400, plot_w), max(240, plot_h)), progress=progress)
    canvas.paste(plot_img, (card_rect[0] + inner_pad_x, card_rect[1] + inner_pad_top))

    if source:
        src_font = load_font("sans", max(16, int(h * 0.018)))
        draw = ImageDraw.Draw(canvas)
        draw.text(
            (card_rect[0] + inner_pad_x, card_rect[3] - 34),
            f"資料來源：{source}",
            font=src_font,
            fill=PALETTE["muted"],
        )

    return canvas
