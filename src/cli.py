"""CLI and resumable pipeline orchestrator for 16:9 long-form financial documentaries."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import time
import traceback
from typing import Any, Dict, List

from src.config import Config
from src.content.asset_loader import LocalAssetResolver
from src.content.script_loader import validate_and_normalize_script
from src.export.file_exporter import FileExporter
from src.graphics.scenes import SCENE_RENDERER_VERSION
from src.graphics.thumbnail import infer_default_thumbnail_spec, render_youtube_thumbnail
from src.pipeline.checkpoint import (
    build_run_identity,
    can_reuse_stage,
    create_checkpoint,
    find_latest_checkpoint,
    hash_json,
    invalidate_downstream,
    mark_stage_failed,
    mark_stage_success,
    save_checkpoint,
)
from src.production.audio_engine import build_master_audio, get_audio_duration, normalize_wav_file
from src.production.storyboard import render_storyboard_contact_sheet
from src.production.subtitle_renderer import SUBTITLE_RENDERER_VERSION, SubtitleRenderer
from src.production.tts_generator import TTSGenerator, generate_dry_run_wav
from src.production.video_engine import (
    VIDEO_ENGINE_VERSION,
    assemble_final_video,
    render_segment_clip,
    resolve_video_encoder,
)
from src.runtime import configure_local_temp_env


CONTENT_DIR = Path("content")


class InputFileError(Exception):
    pass


def main() -> int:
    configure_local_temp_env()

    parser = argparse.ArgumentParser(
        description=(
            "News Video Generator - render 16:9 long-form financial documentaries "
            "from local scripts, editorial illustrations & programmatic motion graphics (TTS API only)"
        )
    )
    parser.add_argument(
        "--content",
        type=str,
        required=True,
        help='Prepared content bundle directory or JSON file under content/, e.g. "content/demo_tsmc_storm"',
    )
    parser.add_argument("--topic", type=str, help="Optional topic label")
    parser.add_argument("--output", type=str, help="Custom output filename without extension")
    parser.add_argument(
        "--preview-storyboard",
        action="store_true",
        help="Generate a 16:9 storyboard contact sheet PNG without calling Gemini TTS",
    )
    parser.add_argument(
        "--thumbnail-only",
        action="store_true",
        help="Generate only the 1280x720 high-CTR YouTube thumbnail JPEG into output/ (zero TTS calls)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Render full 16:9 MP4 using local silent timing tracks (zero Gemini TTS API calls)",
    )
    parser.add_argument(
        "--force-rerun-all",
        action="store_true",
        help="Ignore checkpoints and recompute every stage",
    )
    parser.add_argument(
        "--no-burn-subtitles",
        action="store_true",
        help="Skip hard-burning ASS subtitles into the video (still exports clean .srt)",
    )

    if len(sys.argv) == 1:
        parser.print_help()
        print("\nExamples:")
        print('  uv run generate.py --content "content/demo_tsmc_storm" --preview-storyboard')
        print('  uv run generate.py --content "content/demo_tsmc_storm" --dry-run --output demo_preview')
        return 0

    args = parser.parse_args()

    if args.preview_storyboard:
        print("\n*** News Video Generator (16:9 Storyboard Preview Only) ***")
        print(f"Content: {args.content}\n")
        try:
            preview_path = run_storyboard_preview(
                content=args.content,
                output_filename=args.output,
            )
        except InputFileError as exc:
            print(f"Input error: {exc}")
            return 1
        except Exception as exc:
            print(f"\nError: {exc}")
            traceback.print_exc()
            return 1
        else:
            print(f"\nSuccess! 16:9 storyboard saved to: {preview_path}")
            return 0

    if args.thumbnail_only:
        print("\n*** News Video Generator (16:9 YouTube Thumbnail Only) ***")
        print(f"Content: {args.content}\n")
        try:
            thumb_path = run_thumbnail_only(
                content=args.content,
                output_filename=args.output,
            )
        except InputFileError as exc:
            print(f"Input error: {exc}")
            return 1
        except Exception as exc:
            print(f"\nError: {exc}")
            traceback.print_exc()
            return 1
        else:
            print(f"\nSuccess! 1280x720 YouTube thumbnail saved to: {thumb_path}")
            return 0

    mode_label = "DRY-RUN (No TTS API)" if args.dry_run else "Local Graphics + Gemini TTS Only"
    print(f"\n*** News Video Generator 16:9 ({mode_label}) ***")
    print(f"Content: {args.content}\n")

    try:
        result = run_pipeline(
            content=args.content,
            topic=args.topic,
            output_filename=args.output,
            force_rerun_all=args.force_rerun_all,
            dry_run=args.dry_run,
            burn_subtitles=not args.no_burn_subtitles,
        )
    except InputFileError as exc:
        print(f"Input error: {exc}")
        return 1
    except Exception as exc:
        print(f"\nError: {exc}")
        traceback.print_exc()
        return 1
    else:
        print(f"\nSuccess! Video saved to: {result['video']}")
        print(f"Script saved to: {result['script']}")
        if result.get("srt"):
            print(f"Subtitles saved to: {result['srt']}")
        if result.get("chapters"):
            print(f"YouTube chapters saved to: {result['chapters']}")
        if result.get("thumbnail"):
            print(f"YouTube thumbnail saved to: {result['thumbnail']}")
        return 0


def run_storyboard_preview(content: str, output_filename: str | None = None) -> Path:
    if not content or not str(content).strip():
        raise InputFileError("Missing --content path or bundle name")

    script_source = _load_script_source(content)
    bundle_dir = script_source["path"].parent
    raw_script = _parse_script_json(script_source)
    prepared_script = validate_and_normalize_script(raw_script)

    config = Config(allow_missing=True)
    config.ensure_directories()
    configure_local_temp_env(temp_rel=config.paths.temp_dir)

    name = (output_filename or bundle_dir.name or script_source["path"].stem).strip()
    output_path = Path(config.paths.work_dir) / f"storyboard_{name}.png"
    return render_storyboard_contact_sheet(
        script=prepared_script,
        bundle_dir=bundle_dir,
        output_path=output_path,
        assets_library_dir=config.paths.assets_library_dir,
        shared_assets_library_dir=config.paths.shared_assets_library_dir,
    )


def _render_episode_thumbnail(
    script: Dict[str, Any],
    bundle_dir: Path,
    resolver: LocalAssetResolver,
    output_path: Path,
) -> Path:
    spec = dict(script.get("thumbnail") or infer_default_thumbnail_spec(script))
    img_ref = spec.get("image") or spec.get("asset_file")
    img_path = resolver.resolve_image_path(str(img_ref), bundle_dir) if img_ref else None
    return render_youtube_thumbnail(spec=spec, image_path=img_path, output_path=output_path)


def run_thumbnail_only(content: str, output_filename: str | None = None) -> Path:
    if not content or not str(content).strip():
        raise InputFileError("Missing --content path or bundle name")

    script_source = _load_script_source(content)
    bundle_dir = script_source["path"].parent
    raw_script = _parse_script_json(script_source)
    prepared_script = validate_and_normalize_script(raw_script)

    config = Config(allow_missing=True)
    config.ensure_directories()
    configure_local_temp_env(temp_rel=config.paths.temp_dir)

    resolver = LocalAssetResolver(
        assets_library_dir=config.paths.assets_library_dir,
        shared_assets_library_dir=config.paths.shared_assets_library_dir,
    )
    clean_name = FileExporter._sanitize_filename(
        (output_filename or bundle_dir.name or script_source["path"].stem).strip()
    )
    out_path = Path(config.paths.output_dir) / f"{clean_name}_thumbnail.jpg"
    return _render_episode_thumbnail(prepared_script, bundle_dir, resolver, out_path)


def run_pipeline(
    content: str,
    topic: str | None = None,
    output_filename: str | None = None,
    force_rerun_all: bool = False,
    dry_run: bool = False,
    burn_subtitles: bool = True,
) -> Dict[str, str]:
    t0 = time.monotonic()
    if not content or not str(content).strip():
        raise InputFileError("Missing --content path or bundle name")

    script_source = _load_script_source(content)
    bundle_dir = script_source["path"].parent
    raw_script = _parse_script_json(script_source)
    prepared_script = validate_and_normalize_script(raw_script)

    resolved_topic = (
        topic.strip()
        if topic and topic.strip()
        else prepared_script.get("title") or bundle_dir.name or script_source["path"].stem
    )

    config = Config(allow_missing=dry_run)
    config.validate(require_tts_keys=not dry_run)
    configure_local_temp_env(temp_rel=config.paths.temp_dir)

    resolver = LocalAssetResolver(
        assets_library_dir=config.paths.assets_library_dir,
        shared_assets_library_dir=config.paths.shared_assets_library_dir,
    )
    # Fail fast if any referenced local image asset is missing before spending TTS quota!
    image_signatures = resolver.collect_signatures(prepared_script, bundle_dir)

    work_root = Path(config.paths.work_dir)
    run_identity = build_run_identity(resolved_topic, config, dry_run=dry_run)
    work_dir = None
    checkpoint = None
    if not force_rerun_all:
        work_dir, checkpoint = find_latest_checkpoint(work_root, run_identity)

    if work_dir and checkpoint and not force_rerun_all:
        print(f"[RESUME] Reusing checkpoint directory: {work_dir}")
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        work_dir = work_root / f"doc_{timestamp}"
        work_dir.mkdir(parents=True, exist_ok=True)
        checkpoint = create_checkpoint(run_identity)
        save_checkpoint(work_dir, checkpoint)
        print(f"[INIT] Working directory (D: drive): {work_dir}")

    base_fingerprint = hash_json(
        {
            "topic": resolved_topic,
            "identity": run_identity,
            "segment_count": len(prepared_script["segments"]),
        }
    )

    # Step 1: Script normalization & checkpoint
    script_file = work_dir / "script.json"
    script_fingerprint = hash_json(
        {
            "base": base_fingerprint,
            "stage": "script",
            "source_text": script_source["text"],
        }
    )
    script_reused, script_reason = can_reuse_stage(checkpoint, "script", script_fingerprint, [script_file])
    if script_reused:
        print("[Step 1][REUSED] Script from checkpoint")
        script = _read_json(script_file)
    else:
        print(f"[Step 1][LOAD] Validated {len(prepared_script['segments'])} documentary segments ({script_reason})")
        invalidate_downstream(checkpoint, "script")
        script = prepared_script
        _write_json(script_file, script)
        mark_stage_success(checkpoint, "script", script_fingerprint, artifacts={"script_file": str(script_file)})
        save_checkpoint(work_dir, checkpoint)

    # Step 2: Narration Audio (Gemini TTS multi-key round-robin OR local dry-run timing track)
    audio_dir = work_dir / "audio"
    norm_audio_dir = work_dir / "audio_norm"
    audio_dir.mkdir(parents=True, exist_ok=True)
    norm_audio_dir.mkdir(parents=True, exist_ok=True)

    tts_segments = [s for s in script["segments"] if s.get("narration")]
    tts_fingerprint = hash_json(
        {
            "base": base_fingerprint,
            "stage": "tts",
            "dry_run": dry_run,
            "segments": [
                {"id": s["id"], "narration": s["narration"], "tts_style": s.get("tts_style")}
                for s in tts_segments
            ],
        }
    )
    expected_wavs = [audio_dir / f"{s['id']}.wav" for s in tts_segments]
    tts_reused, tts_reason = can_reuse_stage(checkpoint, "tts", tts_fingerprint, expected_wavs)

    audio_map: Dict[str, Path] = {}
    norm_audio_map: Dict[str, Path] = {}

    if tts_reused:
        print(f"[Step 2][REUSED] All {len(tts_segments)} audio tracks from checkpoint")
        for s in tts_segments:
            raw_wav = audio_dir / f"{s['id']}.wav"
            norm_wav = norm_audio_dir / f"{s['id']}.wav"
            if not norm_wav.exists():
                normalize_wav_file(raw_wav, norm_wav, tempo=config.audio.narration_tempo)
            audio_map[s["id"]] = raw_wav
            norm_audio_map[s["id"]] = norm_wav
    else:
        print(f"[Step 2][AUDIO] Generating {len(tts_segments)} narration tracks ({tts_reason})")
        tts_client = (
            None
            if dry_run
            else TTSGenerator(config.audio, config.api, cache_dir=config.paths.work_dir)
        )

        for idx, s in enumerate(tts_segments, start=1):
            seg_id = s["id"]
            raw_wav = audio_dir / f"{seg_id}.wav"
            norm_wav = norm_audio_dir / f"{seg_id}.wav"

            if raw_wav.exists() and raw_wav.stat().st_size > 0 and not force_rerun_all:
                print(f"  [{idx}/{len(tts_segments)}] Reused cached audio {raw_wav.name}")
            elif dry_run:
                generate_dry_run_wav(s["narration"], raw_wav)
                print(f"  [{idx}/{len(tts_segments)}] Dry-run silent track {raw_wav.name}")
            else:
                assert tts_client is not None
                tts_client.generate(s["narration"], str(raw_wav), style_override=s.get("tts_style"))
                print(f"  [{idx}/{len(tts_segments)}] Generated TTS {raw_wav.name}")

            normalize_wav_file(raw_wav, norm_wav, tempo=config.audio.narration_tempo)
            audio_map[seg_id] = raw_wav
            norm_audio_map[seg_id] = norm_wav

        mark_stage_success(checkpoint, "tts", tts_fingerprint, artifacts={"audio_dir": str(audio_dir)})
        save_checkpoint(work_dir, checkpoint)

    # Step 3: Build exact documentary timeline, chapter timestamps, and per-segment cached MP4 clips
    encoder = resolve_video_encoder(config.video)
    print(f"[Step 3][ENCODER] {encoder.note}")

    clips_dir = work_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    clip_fps = config.video.fps
    frame_size = (int(config.video.resolution[0]), int(config.video.resolution[1]))

    timeline_entries: List[Dict[str, Any]] = []
    subtitle_segments: List[Dict[str, Any]] = []
    chapters: List[tuple[float, str]] = []
    seen_chapters: set[str] = set()
    clip_paths: List[Path] = []
    current_time = 0.0

    saved_clip_fps: Dict[str, str] = checkpoint.setdefault("clip_fingerprints", {})

    for seg in script["segments"]:
        seg_id = seg["id"]
        vtype = seg["visual"]["type"]
        raw_wav = audio_map.get(seg_id)
        norm_wav = norm_audio_map.get(seg_id)

        if norm_wav is not None:
            speech_dur = get_audio_duration(norm_wav)
            pad = config.audio.chapter_pause_seconds if vtype == "chapter_card" else config.audio.segment_padding_seconds
            seg_duration = max(float(seg.get("duration") or 0.0), speech_dur + pad)
            audio_start = current_time + (0.25 if vtype == "chapter_card" else 0.05)
        elif raw_wav is not None:
            speech_dur = get_audio_duration(raw_wav)
            pad = config.audio.chapter_pause_seconds if vtype == "chapter_card" else config.audio.segment_padding_seconds
            seg_duration = max(float(seg.get("duration") or 0.0), speech_dur + pad)
            audio_start = current_time + (0.25 if vtype == "chapter_card" else 0.05)
        else:
            speech_dur = 0.0
            seg_duration = float(seg.get("duration") or 2.2)
            audio_start = current_time

        # Quantize duration to exact frame boundary so concat video & master audio never drift!
        frame_count = max(1, int(round(seg_duration * clip_fps)))
        exact_duration = frame_count / float(clip_fps)

        # Record YouTube chapter markers on first occurrence of each chapter name or chapter_card
        chapter_title = seg.get("chapter") or (seg["visual"].get("title") if vtype == "chapter_card" else "")
        if chapter_title and chapter_title not in seen_chapters:
            chapters.append((current_time, chapter_title))
            seen_chapters.add(chapter_title)

        # Default subtle SFX for documentary rhythm
        sfx_kind = seg.get("sfx")
        if not sfx_kind:
            if vtype == "chapter_card":
                sfx_kind = "chime"
            elif vtype == "newspaper_highlight":
                sfx_kind = "marker"

        resolved_img = resolver.resolve_segment_asset(seg, bundle_dir)
        clip_path = clips_dir / f"{seg_id}.mp4"
        visual_seg_payload = {
            "id": seg.get("id"),
            "index": seg.get("index"),
            "chapter": seg.get("chapter"),
            "visual": seg.get("visual"),
            "callout": seg.get("callout"),
        }
        clip_fp = hash_json(
            {
                "segment_visual": visual_seg_payload,
                "exact_duration": exact_duration,
                "size": list(frame_size),
                "fps": clip_fps,
                "image_sig": image_signatures.get(seg_id),
                "scene_renderer_version": SCENE_RENDERER_VERSION,
                "video_engine_version": VIDEO_ENGINE_VERSION,
                "encoder": encoder.codec,
            }
        )

        if (
            not force_rerun_all
            and clip_path.exists()
            and clip_path.stat().st_size > 0
            and saved_clip_fps.get(seg_id) == clip_fp
        ):
            print(f"  [CLIP][REUSED] {seg_id}.mp4 ({vtype}, {exact_duration:.1f}s)")
        else:
            c_t0 = time.monotonic()
            render_segment_clip(
                segment=seg,
                duration=exact_duration,
                output_path=clip_path,
                encoder=encoder,
                size=frame_size,
                fps=clip_fps,
                resolved_image_path=resolved_img,
            )
            saved_clip_fps[seg_id] = clip_fp
            save_checkpoint(work_dir, checkpoint)
            print(
                f"  [CLIP][RENDER] {seg_id}.mp4 ({vtype}, {exact_duration:.1f}s) "
                f"in {time.monotonic() - c_t0:.1f}s",
                flush=True,
            )

        clip_paths.append(clip_path)
        timeline_entries.append(
            {
                "id": seg_id,
                "start_time": current_time,
                "duration": exact_duration,
                "audio_start": audio_start,
                "audio_path": str(raw_wav) if raw_wav else None,
                "normalized_audio_path": str(norm_wav) if norm_wav else None,
                "mood": seg.get("mood", "analysis"),
                "sfx": sfx_kind,
            }
        )

        if seg.get("narration"):
            sub_entry: Dict[str, Any] = {
                "start_time": audio_start,
                "end_time": min(current_time + exact_duration, audio_start + speech_dur),
                "text": seg["narration"],
            }
            if seg.get("subtitles"):
                sub_entry["subtitles"] = seg["subtitles"]
            subtitle_segments.append(sub_entry)

        current_time += exact_duration

    total_duration = current_time

    # Step 4: Generate SRT (for YouTube) + styled 16:9 ASS (for libass burn-in)
    srt_path = work_dir / "subtitles.srt"
    ass_path = work_dir / "subtitles.ass"
    sub_renderer = SubtitleRenderer(resolution=frame_size)
    sub_renderer.generate_files(subtitle_segments, srt_path, ass_path)
    print(f"[Step 4][SUBTITLES] Generated {srt_path.name} and {ass_path.name}")

    # Step 5: Master Audio Mix (Narration + Synthesized SFX + BGM)
    master_audio_path = work_dir / "master_audio.m4a"
    print(f"[Step 5][AUDIO MIX] Mixing master documentary audio ({total_duration:.1f}s)...")
    build_master_audio(
        timeline_entries=timeline_entries,
        total_duration=total_duration,
        output_path=master_audio_path,
        sfx_dir=work_dir / "sfx",
        music_dirs=[config.paths.music_dir, config.paths.shared_music_dir],
        bgm_volume=config.audio.background_music_volume,
        sfx_volume=config.audio.sfx_volume,
        bgm_ducking=config.audio.bgm_ducking_enabled,
    )

    # Step 6: Final Fast Assembly (Concat Clips + Master Audio + libass Subtitles)
    final_video_path = work_dir / "final_video.mp4"
    print(f"[Step 6][FINAL RENDER] Assembling 16:9 documentary ({encoder.codec})...")
    assemble_final_video(
        clip_paths=clip_paths,
        master_audio_path=master_audio_path,
        output_path=final_video_path,
        encoder=encoder,
        work_dir=work_dir,
        ass_subtitle_path=ass_path,
        burn_subtitles=burn_subtitles,
    )

    # Step 7: Render 1280x720 high-CTR YouTube thumbnail & export all episode deliverables
    thumbnail_path = work_dir / "thumbnail.jpg"
    _render_episode_thumbnail(script, bundle_dir, resolver, thumbnail_path)
    print(f"[Step 7][THUMBNAIL] Generated 1280x720 YouTube cover: {thumbnail_path.name}")

    exporter = FileExporter()
    out_name = output_filename or (bundle_dir.name if bundle_dir != CONTENT_DIR else resolved_topic)
    result = exporter.export(
        video_path=final_video_path,
        script=script,
        output_dir=config.paths.output_dir,
        filename=out_name,
        srt_path=srt_path,
        chapters=chapters,
        thumbnail_path=thumbnail_path,
    )
    print(f"[DONE] Total elapsed: {time.monotonic() - t0:.1f}s (video duration: {total_duration:.1f}s)")
    return result


def _load_script_source(content: str) -> Dict[str, Any]:
    path = _resolve_source_file(content, CONTENT_DIR, ".json")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise InputFileError(f"Cannot read content file: {path}") from exc
    if not text.strip():
        raise InputFileError(f"Empty content file: {path}")
    return {"path": path, "text": text}


def _parse_script_json(script_source: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return json.loads(script_source["text"])
    except json.JSONDecodeError as exc:
        raise InputFileError(f"Invalid content JSON: {script_source['path']}") from exc


def _resolve_source_file(value: str, base_dir: Path, extension: str) -> Path:
    raw_path = Path(value)
    dir_candidates = [raw_path]
    if not raw_path.is_absolute():
        dir_candidates.append(base_dir / raw_path)

    for directory in dir_candidates:
        if directory.is_dir():
            candidates = [directory / "metadata.json"]
            if directory.name:
                candidates.append(directory / f"{directory.name}{extension}")
            candidates.extend(sorted(directory.glob(f"*{extension}")))
            for candidate in candidates:
                if candidate.is_file():
                    return candidate
            raise InputFileError(f"Content directory does not contain a usable JSON file: {value}")

    file_candidates = []
    if raw_path.suffix:
        file_candidates.append(raw_path)
        if not raw_path.is_absolute() and len(raw_path.parts) == 1:
            file_candidates.append(base_dir / raw_path)
    else:
        file_candidates.append(raw_path.with_suffix(extension))
        if not raw_path.is_absolute() and len(raw_path.parts) == 1:
            file_candidates.append(base_dir / raw_path.with_suffix(extension))

    for candidate in file_candidates:
        if candidate.is_file():
            return candidate

    raise InputFileError(f"Content file not found: {value}")


def _read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
