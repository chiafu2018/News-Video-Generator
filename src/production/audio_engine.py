"""Pure NumPy + FFmpeg documentary audio engine: atempo, normalization, SFX, and ducked BGM."""
from __future__ import annotations

import math
from pathlib import Path
import subprocess
from typing import Any, Dict, List
import wave

import numpy as np


MASTER_SAMPLE_RATE = 48000
TTS_TARGET_DBFS = -16.0
TTS_MAX_GAIN_DB = 12.0
TTS_HEADROOM_DB = 1.0


def get_audio_duration(audio_path: str | Path) -> float:
    """Get exact audio duration in seconds (fast stdlib wave for WAV, ffprobe fallback)."""
    path = Path(audio_path)
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return frames / float(rate) if rate > 0 else 0.0

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def _apply_atempo_wav(input_path: Path, output_path: Path, tempo: float) -> None:
    """Apply studio pitch-preserving time-stretch via FFmpeg atempo (0.5..2.0)."""
    clamped = max(0.5, min(2.0, float(tempo)))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(input_path),
            "-filter:a",
            f"atempo={clamped:.4f}",
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ],
        check=True,
    )


def normalize_wav_file(
    input_path: str | Path,
    output_path: str | Path,
    target_dbfs: float = TTS_TARGET_DBFS,
    max_gain_db: float = TTS_MAX_GAIN_DB,
    headroom_db: float = TTS_HEADROOM_DB,
    tempo: float = 1.0,
) -> str:
    """Optional pitch-preserving atempo + peak-safe RMS normalization of a 16-bit PCM WAV file."""
    in_path = Path(input_path)
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    source_path = in_path
    temp_tempo_path: Path | None = None
    if abs(float(tempo) - 1.0) >= 0.01:
        temp_tempo_path = out_path.with_name(f".{out_path.stem}_tempo.wav")
        _apply_atempo_wav(in_path, temp_tempo_path, float(tempo))
        source_path = temp_tempo_path

    try:
        with wave.open(str(source_path), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())

        if sampwidth != 2 or not raw:
            out_path.write_bytes(source_path.read_bytes())
            return str(out_path)

        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        peak = float(np.max(np.abs(samples)))
        rms = float(np.sqrt(np.mean(samples * samples)))

        if peak < 1e-6 or rms < 1e-6:
            out_path.write_bytes(source_path.read_bytes())
            return str(out_path)

        cur_dbfs = 20.0 * math.log10(rms)
        peak_dbfs = 20.0 * math.log10(peak)
        desired_gain_db = target_dbfs - cur_dbfs
        max_safe_gain_db = -headroom_db - peak_dbfs
        gain_db = max(-max_gain_db, min(desired_gain_db, max_gain_db, max_safe_gain_db))
        gain = 10.0 ** (gain_db / 20.0)

        scaled = np.clip(samples * gain, -1.0, 1.0)
        pcm_out = (scaled * 32767.0).astype(np.int16).tobytes()

        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(2)
            wf.setframerate(framerate)
            wf.writeframes(pcm_out)
        return str(out_path)
    finally:
        if temp_tempo_path is not None:
            temp_tempo_path.unlink(missing_ok=True)


def synthesize_sfx_wav(kind: str, output_path: str | Path, sample_rate: int = 24000) -> str:
    """Synthesize subtle documentary transition SFX locally (zero external downloads)."""
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    kind = (kind or "chime").strip().lower()
    if kind == "whoosh":
        duration = 0.55
        t = np.linspace(0.0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
        rng = np.random.default_rng(42)
        noise = rng.normal(0.0, 1.0, size=t.shape).astype(np.float32)
        kernel = np.ones(45, dtype=np.float32) / 45.0
        filtered = np.convolve(noise, kernel, mode="same")
        env = np.sin(np.pi * t / duration) ** 2
        sig = filtered * env * 0.42
    elif kind == "marker":
        duration = 0.22
        t = np.linspace(0.0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
        env = np.exp(-t * 16.0)
        sig = (np.sin(2 * np.pi * 640.0 * t) * 0.5 + np.sin(2 * np.pi * 1280.0 * t) * 0.25) * env * 0.25
    else:
        duration = 1.15
        t = np.linspace(0.0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
        env1 = np.exp(-t * 4.2) * np.minimum(1.0, t / 0.015)
        t2 = np.maximum(0.0, t - 0.14)
        env2 = np.where(t >= 0.14, np.exp(-t2 * 3.6) * np.minimum(1.0, t2 / 0.015), 0.0)
        tone1 = np.sin(2 * np.pi * 587.33 * t) + 0.25 * np.sin(2 * np.pi * 1174.66 * t)
        tone2 = np.sin(2 * np.pi * 880.00 * t2) + 0.20 * np.sin(2 * np.pi * 1760.00 * t2)
        sig = (tone1 * env1 * 0.35 + tone2 * env2 * 0.32)

    pcm = (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return str(out_path)


def resolve_bgm_tracks(music_dirs: List[Path | str]) -> Dict[str, Path]:
    """Find optional mood-specific BGM tracks (tension/analysis/outro) or fallback music.mp3."""
    found: Dict[str, Path] = {}
    mood_names = ("tension", "analysis", "outro", "music")
    exts = (".mp3", ".wav", ".m4a")

    for raw_dir in music_dirs:
        if not raw_dir:
            continue
        directory = Path(raw_dir)
        if not directory.is_dir():
            continue
        for mood in mood_names:
            if mood in found:
                continue
            for ext in exts:
                candidate = directory / f"{mood}{ext}"
                if candidate.is_file():
                    try:
                        with open(candidate, "rb") as probe:
                            probe.read(1)
                    except OSError:
                        continue
                    found[mood] = candidate.resolve()
                    break
    return found


def build_master_audio(
    timeline_entries: List[Dict[str, Any]],
    total_duration: float,
    output_path: Path,
    sfx_dir: Path,
    music_dirs: List[Path | str],
    bgm_volume: float = 0.045,
    sfx_volume: float = 0.18,
    bgm_ducking: bool = True,
) -> Path:
    """
    Assemble the complete documentary soundtrack in one fast FFmpeg pass:
    - Normalized narration clips placed at exact millisecond offsets -> combined [voice_bus]
    - Subtle synthesized chapter chimes / transition SFX
    - Optional looping BGM (~24 dB below speech) with FFmpeg sidechaincompress auto-ducking
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sfx_dir.mkdir(parents=True, exist_ok=True)

    sfx_files: Dict[str, Path] = {}
    for kind in ("chime", "whoosh", "marker"):
        sfx_path = sfx_dir / f"sfx_{kind}.wav"
        if not sfx_path.exists():
            synthesize_sfx_wav(kind, sfx_path)
        sfx_files[kind] = sfx_path

    # Input 0: base silent bed guarantees exact video duration
    cmd: List[str] = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-t",
        f"{total_duration:.3f}",
        "-i",
        f"anullsrc=r={MASTER_SAMPLE_RATE}:cl=stereo",
    ]
    filter_parts: List[str] = []
    nar_labels: List[str] = []
    sfx_labels: List[str] = []
    input_idx = 1

    # 1. Add narration tracks and transition SFX at exact timeline offsets
    for entry in timeline_entries:
        audio_path = entry.get("normalized_audio_path") or entry.get("audio_path")
        if audio_path and Path(audio_path).is_file():
            delay_ms = max(0, int(round(float(entry["audio_start"]) * 1000)))
            cmd.extend(["-i", str(audio_path)])
            lbl = f"nar{input_idx}"
            filter_parts.append(
                f"[{input_idx}:a]aresample={MASTER_SAMPLE_RATE},aformat=channel_layouts=stereo,"
                f"adelay={delay_ms}|{delay_ms}[{lbl}]"
            )
            nar_labels.append(f"[{lbl}]")
            input_idx += 1

        sfx_kind = entry.get("sfx")
        if sfx_kind in sfx_files:
            sfx_delay_ms = max(0, int(round(float(entry["start_time"]) * 1000)))
            cmd.extend(["-i", str(sfx_files[sfx_kind])])
            lbl = f"sfx{input_idx}"
            filter_parts.append(
                f"[{input_idx}:a]aresample={MASTER_SAMPLE_RATE},aformat=channel_layouts=stereo,"
                f"volume={sfx_volume:.3f},adelay={sfx_delay_ms}|{sfx_delay_ms}[{lbl}]"
            )
            sfx_labels.append(f"[{lbl}]")
            input_idx += 1

    # Combine narration into a single [voice_bus] so sidechaincompress reacts to all speech cleanly
    final_mix_labels: List[str] = ["[0:a]"]
    has_voice_bus = False
    if nar_labels:
        has_voice_bus = True
        voice_inputs = "".join(["[0:a]"] + nar_labels)
        filter_parts.append(
            f"{voice_inputs}amix=inputs={len(nar_labels) + 1}:duration=first:dropout_transition=0:normalize=0,"
            f"asplit=2[voice_mix][voice_sc]"
        )
        final_mix_labels = ["[voice_mix]"]

    final_mix_labels.extend(sfx_labels)

    # 2. Add looping low-volume BGM with automatic sidechain ducking whenever narration speaks
    bgm_tracks = resolve_bgm_tracks(music_dirs)
    bgm_choice = bgm_tracks.get("analysis") or bgm_tracks.get("music") or bgm_tracks.get("tension")
    if bgm_choice and bgm_volume > 0:
        cmd.extend(["-stream_loop", "-1", "-i", str(bgm_choice)])
        fade_in = min(1.0, total_duration * 0.15)
        fade_out = min(2.0, total_duration * 0.25)
        fade_out_st = max(0.0, total_duration - fade_out)
        filter_parts.append(
            f"[{input_idx}:a]aresample={MASTER_SAMPLE_RATE},aformat=channel_layouts=stereo,"
            f"atrim=0:{total_duration:.3f},volume={bgm_volume:.3f},"
            f"afade=t=in:st=0:d={fade_in:.2f},"
            f"afade=t=out:st={fade_out_st:.2f}:d={fade_out:.2f}[bgm_low]"
        )
        if bgm_ducking and has_voice_bus:
            filter_parts.append(
                "[bgm_low][voice_sc]sidechaincompress=threshold=0.02:ratio=6:attack=25:release=350[bgm_out]"
            )
            final_mix_labels.append("[bgm_out]")
        else:
            if has_voice_bus:
                filter_parts.append("[voice_sc]anullsink")
            final_mix_labels.append("[bgm_low]")
        input_idx += 1
    elif has_voice_bus:
        filter_parts.append("[voice_sc]anullsink")

    if len(final_mix_labels) == 1:
        filter_parts.append(f"{final_mix_labels[0]}alimiter=limit=0.95[aout]")
    else:
        mix_inputs = "".join(final_mix_labels)
        filter_parts.append(
            f"{mix_inputs}amix=inputs={len(final_mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
            f"alimiter=limit=0.95[aout]"
        )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            f"{total_duration:.3f}",
            str(output_path),
        ]
    )

    subprocess.run(cmd, check=True)
    return output_path
