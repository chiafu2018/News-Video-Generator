"""Direct FFmpeg video engine: 4x 8K sub-pixel jitter-free Ken Burns + true 30fps xfade motion graphics + libass."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
from typing import Any, Dict, List, Tuple

from src.config import VideoConfig
from src.graphics.scenes import build_ken_burns_overlay, build_segment_xfade_stages


VIDEO_ENGINE_VERSION = 3


@dataclass
class ResolvedEncoder:
    codec: str
    extra_args: List[str]
    is_hardware: bool
    note: str


def probe_nvenc_available() -> tuple[bool, str]:
    """Run a tiny 0.1s null encode to verify whether h264_nvenc works with the current NVIDIA driver."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=640x360:d=0.1:r=30",
        "-c:v",
        "h264_nvenc",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        return True, "RTX NVENC (h264_nvenc) active"
    reason = (res.stderr or "").strip().splitlines()
    short_reason = " | ".join(reason[:2]) if reason else f"exit code {res.returncode}"
    return False, short_reason


def resolve_video_encoder(video_config: VideoConfig) -> ResolvedEncoder:
    """Resolve the fastest working H.264 encoder based on config and runtime driver support."""
    requested = (video_config.codec or "auto").strip().lower()

    if requested in ("auto", "h264_nvenc"):
        ok, info = probe_nvenc_available()
        if ok:
            return ResolvedEncoder(
                codec="h264_nvenc",
                extra_args=[
                    "-preset",
                    video_config.nvenc_preset,
                    "-rc",
                    "vbr",
                    "-cq",
                    str(video_config.crf),
                    "-b:v",
                    video_config.bitrate,
                ],
                is_hardware=True,
                note=info,
            )
        if requested == "h264_nvenc":
            print(f"[Encoder] h264_nvenc unavailable ({info}); falling back to fast libx264.")
        else:
            print(
                f"[Encoder] NVENC unavailable ({info}). "
                "Using fast multithreaded libx264 (update NVIDIA driver to 570+ to enable 3070 NVENC)."
            )

    return ResolvedEncoder(
        codec="libx264",
        extra_args=[
            "-preset",
            video_config.x264_preset,
            "-crf",
            str(video_config.crf),
            "-threads",
            "0",
        ],
        is_hardware=False,
        note=f"CPU libx264 ({video_config.x264_preset}, crf={video_config.crf})",
    )


def _render_ken_burns_clip_smooth(
    segment: Dict[str, Any],
    duration: float,
    output_path: Path,
    encoder: ResolvedEncoder,
    size: Tuple[int, int],
    fps: int,
    resolved_image_path: Path,
) -> Path:
    """
    Render jitter-free 30fps Ken Burns using 4x (8K) Lanczos supersampling before FFmpeg zoompan
    so internal integer coordinates map to 0.25-pixel sub-pixel steps in 1080p (zero micro-jitter!).
    """
    w, h = int(size[0]), int(size[1])
    total_frames = max(2, int(round(duration * fps)))
    visual = segment["visual"]
    zoom_in = segment.get("index", 1) % 2 == 1
    max_zoom = float(visual.get("max_zoom", 1.10))
    focus_y = min(max(float(visual.get("focus_y", 0.45)), 0.0), 1.0)
    delta = max(0.02, max_zoom - 1.0)

    stage_dir = output_path.parent / f".stage_{segment['id']}"
    stage_dir.mkdir(parents=True, exist_ok=True)
    overlay_path = stage_dir / "overlay.png"
    build_ken_burns_overlay(segment, size=(w, h)).save(overlay_path, format="PNG")

    # 4x supersampling (7680x4320 for 1080p) eliminates FFmpeg zoompan pixel-stepping jitter!
    sw, sh = w * 4, h * 4
    if zoom_in:
        z_expr = f"1+{delta:.5f}*on/{total_frames}"
    else:
        z_expr = f"{max_zoom:.5f}-{delta:.5f}*on/{total_frames}"

    filter_complex = (
        f"[0:v]scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={sw}:{sh},"
        f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*{focus_y:.3f}':"
        f"d={total_frames}:s={w}x{h}:fps={fps}[bg];"
        f"[bg][1:v]overlay=0:0:shortest=1,format=yuv420p[v]"
    )

    tmp_output = output_path.with_suffix(".tmp.mp4")
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(resolved_image_path),
        "-loop",
        "1",
        "-t",
        f"{duration:.4f}",
        "-i",
        str(overlay_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-t",
        f"{duration:.4f}",
        "-an",
        "-c:v",
        encoder.codec,
        *encoder.extra_args,
        "-movflags",
        "+faststart",
        str(tmp_output),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    shutil.rmtree(stage_dir, ignore_errors=True)
    if res.returncode != 0:
        tmp_output.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg Ken Burns failed on {segment.get('id')}: {res.stderr.strip()}")
    tmp_output.replace(output_path)
    return output_path


def _render_xfade_motion_clip(
    segment: Dict[str, Any],
    duration: float,
    output_path: Path,
    encoder: ResolvedEncoder,
    size: Tuple[int, int],
    fps: int,
    resolved_image_path: Path | None,
) -> Path:
    """
    Render silky true-30fps motion graphics using FFmpeg C-native xfade (wiperight/wipeup/fade)
    over compact stage PNGs. Zero low-fps stepping, ~1.5-3.5s per clip!
    """
    stage_dir = output_path.parent / f".stage_{segment['id']}"
    if stage_dir.exists():
        shutil.rmtree(stage_dir, ignore_errors=True)
    stage_dir.mkdir(parents=True, exist_ok=True)

    stages, transition, xf_dur = build_segment_xfade_stages(
        segment=segment,
        duration=duration,
        size=size,
        resolved_image_path=resolved_image_path,
    )

    cmd: List[str] = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for idx, (frame_img, stage_dur) in enumerate(stages):
        fname = f"s{idx:02d}.png"
        frame_img.save(stage_dir / fname, format="PNG", compress_level=1)
        cmd.extend(["-loop", "1", "-framerate", str(fps), "-t", f"{max(0.2, stage_dur):.4f}", "-i", fname])

    filter_parts: List[str] = []
    for idx in range(len(stages)):
        filter_parts.append(f"[{idx}:v]format=yuv420p,fps={fps},settb=AVTB[v{idx}]")

    if len(stages) == 1:
        final_label = "[v0]"
    else:
        cur_label = "[v0]"
        offset = 0.0
        for idx in range(1, len(stages)):
            prev_dur = max(0.2, stages[idx - 1][1])
            eff_xf = min(xf_dur, prev_dur * 0.85, stages[idx][1] * 0.85)
            offset = max(0.0, offset + prev_dur - eff_xf)
            out_label = f"[x{idx}]"
            filter_parts.append(
                f"{cur_label}[v{idx}]xfade=transition={transition}:duration={eff_xf:.4f}:offset={offset:.4f}{out_label}"
            )
            cur_label = out_label
        final_label = cur_label

    tmp_output = output_path.with_suffix(".tmp.mp4")
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            final_label,
            "-t",
            f"{duration:.4f}",
            "-an",
            "-c:v",
            encoder.codec,
            *encoder.extra_args,
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(tmp_output.resolve()),
        ]
    )

    res = subprocess.run(cmd, cwd=str(stage_dir), capture_output=True, text=True)
    shutil.rmtree(stage_dir, ignore_errors=True)
    if res.returncode != 0:
        tmp_output.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg xfade render failed on {segment.get('id')}: {res.stderr.strip()}")
    tmp_output.replace(output_path)
    return output_path


def render_segment_clip(
    segment: Dict[str, Any],
    duration: float,
    output_path: Path,
    encoder: ResolvedEncoder,
    size: Tuple[int, int] = (1920, 1080),
    fps: int = 30,
    resolved_image_path: Path | None = None,
) -> Path:
    """Render a single cached 16:9 segment MP4 clip at silky native 30fps."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    vtype = segment["visual"]["type"]

    if vtype == "image_ken_burns":
        if resolved_image_path is None:
            raise FileNotFoundError(f"Missing hero image for segment {segment.get('id')}")
        return _render_ken_burns_clip_smooth(
            segment=segment,
            duration=duration,
            output_path=output_path,
            encoder=encoder,
            size=size,
            fps=fps,
            resolved_image_path=resolved_image_path,
        )

    return _render_xfade_motion_clip(
        segment=segment,
        duration=duration,
        output_path=output_path,
        encoder=encoder,
        size=size,
        fps=fps,
        resolved_image_path=resolved_image_path,
    )


def assemble_final_video(
    clip_paths: List[Path],
    master_audio_path: Path,
    output_path: Path,
    encoder: ResolvedEncoder,
    work_dir: Path,
    ass_subtitle_path: Path | None = None,
    burn_subtitles: bool = True,
) -> Path:
    """
    Concatenate cached segment clips + mux master documentary audio + optionally burn styled ASS subtitles
    in a single ultra-fast FFmpeg pass (running inside work_dir so Windows ASS paths need no escaping).
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    concat_list = work_dir / "concat_clips.txt"

    lines = []
    for clip in clip_paths:
        rel = clip.resolve().relative_to(work_dir.resolve()).as_posix()
        lines.append(f"file '{rel}'")
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

    audio_rel = master_audio_path.resolve().relative_to(work_dir.resolve()).as_posix()
    out_rel = output_path.resolve().relative_to(work_dir.resolve()).as_posix()

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        concat_list.name,
        "-i",
        audio_rel,
    ]

    if burn_subtitles and ass_subtitle_path and ass_subtitle_path.is_file():
        ass_rel = ass_subtitle_path.resolve().relative_to(work_dir.resolve()).as_posix()
        cmd.extend(
            [
                "-vf",
                f"ass={ass_rel}",
                "-c:v",
                encoder.codec,
                *encoder.extra_args,
                "-pix_fmt",
                "yuv420p",
            ]
        )
    else:
        cmd.extend(["-c:v", "copy"])

    cmd.extend(
        [
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:a",
            "copy",
            "-shortest",
            "-movflags",
            "+faststart",
            out_rel,
        ]
    )

    res = subprocess.run(cmd, cwd=str(work_dir), capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg final assembly failed: {res.stderr.strip()}")
    return output_path
