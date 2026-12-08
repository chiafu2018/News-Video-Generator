"""YAML-backed runtime configuration for 16:9 long-form financial documentary generation."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    pass


@dataclass
class APIConfig:
    google_gemini_keys: list[str] = field(default_factory=list)

    @property
    def google_gemini_key(self) -> str:
        return self.google_gemini_keys[0] if self.google_gemini_keys else ""


@dataclass
class PathConfig:
    music_dir: str = "music"
    output_dir: str = "output"
    work_dir: str = "work"
    temp_dir: str = "work/.tmp"
    assets_library_dir: str = "assets_library"
    shared_assets_library_dir: str = "D:/Invest-Shorts-Generator/assets_library"
    shared_music_dir: str = "D:/Invest-Shorts-Generator/music"


@dataclass
class VideoConfig:
    resolution: list[int] = field(default_factory=lambda: [1920, 1080])
    fps: int = 30
    codec: str = "auto"  # "auto", "h264_nvenc", or "libx264"
    bitrate: str = "6000k"
    nvenc_preset: str = "p4"
    x264_preset: str = "veryfast"
    crf: int = 20


DEFAULT_B2_VOICE_DESIGN_PROMPT = (
    "A charismatic, energetic 29-year-old Taiwanese male tech and finance YouTuber from Taipei. "
    "Bright, expressive mid-range voice with lively pitch variation and natural excitement, "
    "speaking briskly like enthusiastically sharing a huge Silicon Valley scoop with friends. "
    "Authentic Taiwanese Mandarin accent, engaging and sharp, never stiff or monotone."
)


@dataclass
class AudioConfig:
    google_tts_model: str = "gemini-3.8-flash-tts"
    google_tts_language_code: str = "zh-TW"
    google_tts_voice_name: str = "Alnilam"
    google_tts_voice_design_enabled: bool = True
    google_tts_voice_design_gender: str = "male"
    google_tts_voice_design_display_name: str = "Energetic Taiwan Tech Male"
    google_tts_voice_design_prompt: str = DEFAULT_B2_VOICE_DESIGN_PROMPT
    google_tts_voice_id: str = ""
    # Empty string = B2-A (clean natural energy, zero over-acting).
    # Optional B2-B warmer chatty feel: "lightly upbeat, natural conversational"
    google_tts_style_prompt: str = ""
    google_tts_speed_hint: str = ""
    narration_tempo: float = 1.08
    tts_request_delay_seconds: float = 12.0
    background_music_volume: float = 0.045
    bgm_ducking_enabled: bool = True
    chapter_pause_seconds: float = 0.45
    segment_padding_seconds: float = 0.22
    sfx_volume: float = 0.18


def _clean_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    normalized = str(value).strip()
    return normalized or default


def _optional_str(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
    return bool(value)


def _section(data: dict[str, Any], name: str) -> dict[str, Any]:
    value = data.get(name, {})
    return value if isinstance(value, dict) else {}


def _number(value: Any, default: int | float) -> int | float:
    if value is None:
        return default
    try:
        return type(default)(value)
    except (TypeError, ValueError):
        return default


def _resolution(value: Any, default: list[int]) -> list[int]:
    if not isinstance(value, list) or len(value) != 2:
        return default
    width = _number(value[0], default[0])
    height = _number(value[1], default[1])
    return [int(width), int(height)]


def _gemini_keys(api_data: dict[str, Any]) -> list[str]:
    numbered_keys: list[tuple[int, str]] = []
    for key, value in api_data.items():
        prefix = "google_gemini_key_"
        if not key.startswith(prefix):
            continue
        suffix = key.removeprefix(prefix)
        if suffix.isdigit():
            cleaned = _clean_str(value)
            if cleaned:
                numbered_keys.append((int(suffix), cleaned))

    keys = [value for _, value in sorted(numbered_keys)]
    if keys:
        return keys

    plain_key = _clean_str(api_data.get("google_gemini_key"))
    return [plain_key] if plain_key else []


class Config:
    def __init__(self, config_path: str = "config.yaml", allow_missing: bool = False):
        self.config_path = Path(config_path)

        if not self.config_path.exists():
            if allow_missing:
                data: dict[str, Any] = {}
            else:
                raise ConfigError(
                    f"Config file not found: {config_path}. "
                    "Copy example_config.yaml to config.yaml and add your Gemini TTS key(s)."
                )
        else:
            with open(self.config_path, "r", encoding="utf-8") as handle:
                data = yaml.safe_load(handle) or {}
            if not isinstance(data, dict):
                raise ConfigError(f"Config file must contain a YAML mapping: {config_path}")

        api_data = _section(data, "api")
        self.api = APIConfig(google_gemini_keys=_gemini_keys(api_data))

        paths_data = _section(data, "paths")
        self.paths = PathConfig(
            music_dir=_clean_str(paths_data.get("music_dir"), PathConfig.music_dir),
            output_dir=_clean_str(paths_data.get("output_dir"), PathConfig.output_dir),
            work_dir=_clean_str(paths_data.get("work_dir"), PathConfig.work_dir),
            temp_dir=_clean_str(paths_data.get("temp_dir"), PathConfig.temp_dir),
            assets_library_dir=_clean_str(
                paths_data.get("assets_library_dir"),
                PathConfig.assets_library_dir,
            ),
            shared_assets_library_dir=_clean_str(
                paths_data.get("shared_assets_library_dir"),
                PathConfig.shared_assets_library_dir,
            ),
            shared_music_dir=_clean_str(
                paths_data.get("shared_music_dir"),
                PathConfig.shared_music_dir,
            ),
        )

        video_data = _section(data, "video")
        video_defaults = VideoConfig()
        self.video = VideoConfig(
            resolution=_resolution(video_data.get("resolution"), video_defaults.resolution),
            fps=int(_number(video_data.get("fps"), video_defaults.fps)),
            codec=_clean_str(video_data.get("codec"), video_defaults.codec),
            bitrate=_clean_str(video_data.get("bitrate"), video_defaults.bitrate),
            nvenc_preset=_clean_str(video_data.get("nvenc_preset"), video_defaults.nvenc_preset),
            x264_preset=_clean_str(video_data.get("x264_preset"), video_defaults.x264_preset),
            crf=int(_number(video_data.get("crf"), video_defaults.crf)),
        )

        audio_data = _section(data, "audio")
        self.audio = AudioConfig(
            google_tts_model=_clean_str(
                audio_data.get("google_tts_model"),
                AudioConfig.google_tts_model,
            ),
            google_tts_language_code=_clean_str(
                audio_data.get("google_tts_language_code"),
                AudioConfig.google_tts_language_code,
            ),
            google_tts_voice_name=_clean_str(
                audio_data.get("google_tts_voice_name"),
                AudioConfig.google_tts_voice_name,
            ),
            google_tts_voice_design_enabled=_bool(
                audio_data.get("google_tts_voice_design_enabled"),
                AudioConfig.google_tts_voice_design_enabled,
            ),
            google_tts_voice_design_gender=_clean_str(
                audio_data.get("google_tts_voice_design_gender"),
                AudioConfig.google_tts_voice_design_gender,
            ),
            google_tts_voice_design_display_name=_clean_str(
                audio_data.get("google_tts_voice_design_display_name"),
                AudioConfig.google_tts_voice_design_display_name,
            ),
            google_tts_voice_design_prompt=_optional_str(
                audio_data.get("google_tts_voice_design_prompt"),
                AudioConfig.google_tts_voice_design_prompt,
            ),
            google_tts_voice_id=_optional_str(
                audio_data.get("google_tts_voice_id"),
                AudioConfig.google_tts_voice_id,
            ),
            google_tts_style_prompt=_optional_str(
                audio_data.get("google_tts_style_prompt"),
                AudioConfig.google_tts_style_prompt,
            ),
            google_tts_speed_hint=_optional_str(
                audio_data.get("google_tts_speed_hint"),
                AudioConfig.google_tts_speed_hint,
            ),
            narration_tempo=float(
                _number(
                    audio_data.get("narration_tempo"),
                    AudioConfig.narration_tempo,
                )
            ),
            tts_request_delay_seconds=float(
                _number(
                    audio_data.get("tts_request_delay_seconds"),
                    AudioConfig.tts_request_delay_seconds,
                )
            ),
            background_music_volume=float(
                _number(
                    audio_data.get("background_music_volume"),
                    AudioConfig.background_music_volume,
                )
            ),
            bgm_ducking_enabled=_bool(
                audio_data.get("bgm_ducking_enabled"),
                AudioConfig.bgm_ducking_enabled,
            ),
            chapter_pause_seconds=float(
                _number(
                    audio_data.get("chapter_pause_seconds"),
                    AudioConfig.chapter_pause_seconds,
                )
            ),
            segment_padding_seconds=float(
                _number(
                    audio_data.get("segment_padding_seconds"),
                    AudioConfig.segment_padding_seconds,
                )
            ),
            sfx_volume=float(
                _number(
                    audio_data.get("sfx_volume"),
                    AudioConfig.sfx_volume,
                )
            ),
        )

    def ensure_directories(self) -> None:
        for dir_path in [
            self.paths.music_dir,
            self.paths.output_dir,
            self.paths.work_dir,
            self.paths.temp_dir,
            self.paths.assets_library_dir,
        ]:
            Path(dir_path).mkdir(parents=True, exist_ok=True)

    def validate(self, require_tts_keys: bool = True) -> None:
        if require_tts_keys and not self.api.google_gemini_keys:
            raise ConfigError(
                "No Google Gemini API keys configured for TTS. "
                "Set api.google_gemini_key_1..7 in config.yaml."
            )
        self.ensure_directories()
