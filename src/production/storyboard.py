"""Pre-render 16:9 Storyboard Contact Sheet generator (zero TTS API calls)."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageDraw

from src.content.asset_loader import LocalAssetResolver
from src.graphics.scenes import render_segment_preview_frame
from src.graphics.theme import PALETTE, SUBTITLE_SAFE_TOP_RATIO, load_font
from src.production.subtitle_renderer import parse_subtitle_runs


def _pick_tallest_cue(segment: Dict[str, Any]) -> List[str]:
    cues = segment.get("subtitles") or []
    best: List[str] = []
    for cue in cues:
        if isinstance(cue, list) and cue:
            if (len(cue), sum(len(line) for line in cue)) > (
                len(best),
                sum(len(line) for line in best),
            ):
                best = cue
    if best:
        return best
    if segment.get("visual", {}).get("type") == "chapter_card" and not segment.get("narration"):
        return []
    return ["16:9 底部雙行字幕安全帶預覽（確認不遮擋圖表與重點）"]


def _draw_preview_subtitles(tile: Image.Image, lines: List[str]) -> Image.Image:
    if not lines:
        return tile

    w, h = tile.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    safe_top = int(h * SUBTITLE_SAFE_TOP_RATIO)
    draw.rectangle([(0, safe_top), (w, h)], fill=(255, 200, 40, 48))
    draw.line([(0, safe_top), (w, safe_top)], fill=(255, 208, 42, 230), width=2)

    font = load_font("sans_bold", max(14, int(h * 0.048)))
    outline = 2
    line_heights = []
    for line in lines:
        plain = "".join(t for t, _ in parse_subtitle_runs(line))
        bbox = draw.textbbox((0, 0), plain, font=font, stroke_width=outline)
        line_heights.append((line, bbox[3] - bbox[1]))

    spacing = 4
    block_h = sum(lh for _, lh in line_heights) + spacing * max(0, len(line_heights) - 1)
    y = h - int(h * 0.042) - block_h

    fill_map = {
        "plain": (255, 255, 255, 255),
        "highlight": (255, 213, 79, 255),
        "warning": (255, 107, 107, 255),
    }

    for line, lh in line_heights:
        runs = parse_subtitle_runs(line)
        plain = "".join(t for t, _ in runs)
        full_bbox = draw.textbbox((0, 0), plain, font=font, stroke_width=outline)
        total_w = sum(font.getlength(t) for t, _ in runs) if hasattr(font, "getlength") else (full_bbox[2] - full_bbox[0])
        cx = (w - total_w) / 2.0
        draw_y = y - full_bbox[1]
        for run_text, style in runs:
            draw.text(
                (round(cx), draw_y),
                run_text,
                font=font,
                fill=fill_map.get(style, fill_map["plain"]),
                stroke_width=outline,
                stroke_fill=(28, 28, 28, 255),
            )
            cx += font.getlength(run_text) if hasattr(font, "getlength") else 10
        y += lh + spacing

    return Image.alpha_composite(tile.convert("RGBA"), overlay).convert("RGB")


def render_storyboard_contact_sheet(
    script: Dict[str, Any],
    bundle_dir: Path,
    output_path: Path,
    assets_library_dir: str | Path | None = None,
    shared_assets_library_dir: str | Path | None = None,
    tile_size: Tuple[int, int] = (640, 360),
    columns: int = 3,
) -> Path:
    """Render a full 16:9 storyboard contact sheet of every segment before spending TTS quota."""
    segments = script.get("segments", [])
    if not segments:
        raise ValueError("Script has no segments to preview")

    resolver = LocalAssetResolver(
        assets_library_dir=assets_library_dir,
        shared_assets_library_dir=shared_assets_library_dir,
    )
    tile_w, tile_h = tile_size
    header_font = load_font("sans_bold", 15)
    tiles: List[Image.Image] = []

    for segment in segments:
        resolved_img = resolver.resolve_segment_asset(segment, bundle_dir)
        # Render at native 1920x1080 then downsample cleanly for razor-sharp typography preview
        full_frame = render_segment_preview_frame(segment, resolved_image_path=resolved_img, size=(1920, 1080))
        tile = full_frame.resize(tile_size, Image.Resampling.LANCZOS)

        cue_lines = _pick_tallest_cue(segment)
        tile = _draw_preview_subtitles(tile, cue_lines)

        draw = ImageDraw.Draw(tile)
        vtype = segment["visual"]["type"]
        chapter = segment.get("chapter", "")
        est_sec = segment.get("duration") or max(3.0, len(segment.get("narration", "")) / 4.5)
        badge_text = f"{segment['id']} | {vtype} | {chapter or '-'} | ~{est_sec:.1f}s"
        draw.rectangle([(0, 0), (tile_w, 28)], fill=(18, 26, 42))
        draw.text((10, 5), badge_text, font=header_font, fill=PALETTE["white"])
        tiles.append(tile)

    cols = max(1, min(columns, len(tiles)))
    rows = math.ceil(len(tiles) / cols)
    pad = 18
    sheet_w = cols * tile_w + (cols + 1) * pad
    sheet_h = rows * tile_h + (rows + 1) * pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), color=(224, 228, 236))

    for idx, tile in enumerate(tiles):
        r, c = divmod(idx, cols)
        x = pad + c * (tile_w + pad)
        y = pad + r * (tile_h + pad)
        sheet.paste(tile, (x, y))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, format="PNG")
    return output_path
