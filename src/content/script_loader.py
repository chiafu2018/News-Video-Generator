"""Local 16:9 documentary script validation and normalization (zero external API calls)."""
from __future__ import annotations

from typing import Any, Dict, List


OPTIONAL_METADATA_FIELDS = ("title", "subtitle", "category", "market", "date", "format")
VALID_CALLOUT_TONES = ("gold", "red", "green", "blue")
VALID_MOODS = ("tension", "analysis", "outro", "neutral")
VALID_VISUAL_TYPES = (
    "image_ken_burns",
    "chapter_card",
    "newspaper_highlight",
    "timeline",
    "data_chart",
    "causal_flow",
    "macro_chalkboard",
    "scenario_matrix",
    "portrait_split",
)


def _normalize_callout(raw_callout: Any, segment_index: int) -> Dict[str, str]:
    if isinstance(raw_callout, str):
        value = raw_callout.strip()
        if not value:
            raise ValueError(f"Invalid segment {segment_index}: callout value cannot be empty")
        return {"value": value, "tone": "gold"}

    if not isinstance(raw_callout, dict):
        raise ValueError(
            f"Invalid segment {segment_index}: callout must be a string or object with 'value'"
        )

    value = str(raw_callout.get("value", "")).strip()
    if not value:
        raise ValueError(f"Invalid segment {segment_index}: callout.value cannot be empty")

    tone = str(raw_callout.get("tone", "gold")).strip().lower() or "gold"
    if tone not in VALID_CALLOUT_TONES:
        raise ValueError(
            f"Invalid segment {segment_index}: callout.tone must be one of {', '.join(VALID_CALLOUT_TONES)}"
        )

    normalized: Dict[str, str] = {"value": value, "tone": tone}
    label = str(raw_callout.get("label", "")).strip()
    if label:
        normalized["label"] = label
    return normalized


def _normalize_subtitles(raw_subtitles: Any, segment_index: int) -> List[List[str]]:
    if not isinstance(raw_subtitles, list) or not raw_subtitles:
        raise ValueError(
            f"Invalid segment {segment_index}: subtitles must be a non-empty list of cues"
        )

    normalized_cues: List[List[str]] = []
    for cue_index, cue in enumerate(raw_subtitles, start=1):
        if isinstance(cue, str):
            lines = [line.strip() for line in cue.splitlines() if line.strip()]
        elif isinstance(cue, list):
            lines = [str(line).strip() for line in cue if str(line).strip()]
        else:
            raise ValueError(
                f"Invalid segment {segment_index}: subtitle cue {cue_index} must be string or list"
            )

        if not lines:
            raise ValueError(
                f"Invalid segment {segment_index}: subtitle cue {cue_index} cannot be empty"
            )
        normalized_cues.append(lines)

    return normalized_cues


def _normalize_visual(segment: Dict[str, Any], segment_index: int) -> Dict[str, Any]:
    raw_visual = segment.get("visual")
    if raw_visual is None:
        # Backward-compatible shorthand: if asset_file is provided, default to image_ken_burns.
        asset_file = str(segment.get("asset_file", "")).strip()
        return {
            "type": "image_ken_burns",
            "asset_file": asset_file or f"{segment_index:03d}.png",
        }

    if not isinstance(raw_visual, dict):
        raise ValueError(f"Invalid segment {segment_index}: visual must be an object")

    vtype = str(raw_visual.get("type", "")).strip().lower()
    if vtype not in VALID_VISUAL_TYPES:
        raise ValueError(
            f"Invalid segment {segment_index}: visual.type={vtype!r} must be one of "
            f"{', '.join(VALID_VISUAL_TYPES)}"
        )

    visual = dict(raw_visual)
    visual["type"] = vtype

    # Validate minimal required fields per visual type
    if vtype == "chapter_card":
        if not str(visual.get("title", "")).strip():
            raise ValueError(f"Invalid segment {segment_index}: chapter_card requires 'title'")
    elif vtype == "newspaper_highlight":
        if not str(visual.get("headline", "")).strip():
            raise ValueError(
                f"Invalid segment {segment_index}: newspaper_highlight requires 'headline'"
            )
    elif vtype == "timeline":
        events = visual.get("events")
        if not isinstance(events, list) or len(events) < 2:
            raise ValueError(
                f"Invalid segment {segment_index}: timeline requires 'events' list with >= 2 items"
            )
    elif vtype == "data_chart":
        labels = visual.get("labels")
        series = visual.get("series")
        if not isinstance(labels, list) or not labels:
            raise ValueError(f"Invalid segment {segment_index}: data_chart requires non-empty 'labels'")
        if not isinstance(series, list) or not series:
            raise ValueError(f"Invalid segment {segment_index}: data_chart requires non-empty 'series'")
    elif vtype == "causal_flow":
        nodes = visual.get("nodes")
        if not isinstance(nodes, list) or len(nodes) < 2:
            raise ValueError(
                f"Invalid segment {segment_index}: causal_flow requires 'nodes' list with >= 2 items"
            )
    elif vtype == "macro_chalkboard":
        steps = visual.get("steps") or visual.get("nodes")
        if not isinstance(steps, list) or len(steps) < 2:
            raise ValueError(
                f"Invalid segment {segment_index}: macro_chalkboard requires 'steps' (or 'nodes') list with >= 2 items"
            )
    elif vtype == "scenario_matrix":
        scenarios = visual.get("scenarios")
        if not isinstance(scenarios, list) or len(scenarios) < 2:
            raise ValueError(
                f"Invalid segment {segment_index}: scenario_matrix requires 'scenarios' list with >= 2 items"
            )
    elif vtype == "portrait_split":
        if not str(visual.get("asset_file") or segment.get("asset_file") or "").strip():
            raise ValueError(
                f"Invalid segment {segment_index}: portrait_split requires 'asset_file'"
            )
    elif vtype == "image_ken_burns":
        if not str(visual.get("asset_file") or segment.get("asset_file") or "").strip():
            visual["asset_file"] = f"{segment_index:03d}.png"

    return visual


def validate_and_normalize_script(script: Dict[str, Any]) -> Dict[str, Any]:
    """Validate a prepared 16:9 documentary script JSON and normalize its segment metadata."""
    if not isinstance(script, dict):
        raise ValueError("Invalid script format: root must be an object")

    segments = script.get("segments")
    if not isinstance(segments, list) or not segments:
        raise ValueError("Invalid script format: segments must be a non-empty list")

    normalized_segments: List[Dict[str, Any]] = []
    for index, segment in enumerate(segments, start=1):
        if not isinstance(segment, dict):
            raise ValueError(f"Invalid segment {index}: must be an object")

        visual = _normalize_visual(segment, index)
        narration = str(segment.get("narration", "")).strip()

        # Chapter cards may have optional narration (can run as a 3.2s visual divider with chime).
        if not narration and visual["type"] != "chapter_card":
            raise ValueError(f"Invalid segment {index}: missing narration")

        seg_id = str(segment.get("id", f"{index:03d}")).strip() or f"{index:03d}"
        mood = str(segment.get("mood", "analysis")).strip().lower() or "analysis"
        if mood not in VALID_MOODS:
            raise ValueError(
                f"Invalid segment {index}: mood={mood!r} must be one of {', '.join(VALID_MOODS)}"
            )

        normalized_segment: Dict[str, Any] = {
            "id": seg_id,
            "index": index,
            "narration": narration,
            "visual": visual,
            "mood": mood,
        }

        if segment.get("chapter"):
            normalized_segment["chapter"] = str(segment["chapter"]).strip()

        if segment.get("duration") is not None:
            try:
                dur = float(segment["duration"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid segment {index}: duration must be numeric") from exc
            if dur <= 0:
                raise ValueError(f"Invalid segment {index}: duration must be > 0")
            normalized_segment["duration"] = dur

        raw_asset = visual.get("asset_file") or segment.get("asset_file")
        if raw_asset is not None and str(raw_asset).strip():
            normalized_segment["source_asset"] = str(raw_asset).strip()

        if "subtitles" in segment and segment["subtitles"] is not None:
            normalized_segment["subtitles"] = _normalize_subtitles(segment["subtitles"], index)

        if "callout" in segment and segment["callout"] is not None:
            normalized_segment["callout"] = _normalize_callout(segment["callout"], index)

        if segment.get("tts_style"):
            normalized_segment["tts_style"] = str(segment["tts_style"]).strip()

        if segment.get("sfx"):
            normalized_segment["sfx"] = str(segment["sfx"]).strip().lower()

        normalized_segments.append(normalized_segment)

    normalized_script: Dict[str, Any] = {"segments": normalized_segments}
    for field in OPTIONAL_METADATA_FIELDS:
        value = script.get(field)
        if value is not None:
            cleaned = str(value).strip()
            if cleaned:
                normalized_script[field] = cleaned

    if isinstance(script.get("tags"), list):
        cleaned_tags = [str(item).strip() for item in script["tags"] if str(item).strip()]
        if cleaned_tags:
            normalized_script["tags"] = cleaned_tags

    if isinstance(script.get("thumbnail"), dict):
        normalized_script["thumbnail"] = dict(script["thumbnail"])

    return normalized_script
