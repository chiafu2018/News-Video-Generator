"""Gemini TTS generator with multi-key round-robin rotation and natural documentary pacing."""
from __future__ import annotations

from pathlib import Path
import time
import wave

from google import genai
from google.genai import types

from src.config import AudioConfig


class TTSGenerator:
    """Generate speech audio from text using Gemini TTS with round-robin multi-key rotation."""

    DEFAULT_SAMPLE_RATE = 24000
    DEFAULT_SAMPLE_WIDTH = 2
    MULTI_KEY_PACING_SECONDS = 2.0

    def __init__(self, audio_config: AudioConfig, api_config=None):
        self.audio_config = audio_config
        self.api_config = api_config
        self.client = None
        self._keys = list(getattr(api_config, "google_gemini_keys", []) or [])
        if not self._keys:
            single = getattr(api_config, "google_gemini_key", "")
            if single:
                self._keys = [single]
        if not self._keys:
            raise RuntimeError(
                "Failed to initialize Gemini TTS: no Gemini API keys configured. "
                "Set api.google_gemini_key_1 in config.yaml."
            )

        self._key_index = 0
        self._next_key_index = 0
        self._clients: dict[int, genai.Client] = {}
        self._exhausted_keys: set[int] = set()
        self._last_used_at: dict[int, float] = {}
        self._last_any_request_at: float | None = None

        self.client = self._get_or_init_client(0)

    def _get_or_init_client(self, key_index: int) -> genai.Client:
        if key_index not in self._clients:
            try:
                self._clients[key_index] = genai.Client(
                    api_key=self._keys[key_index],
                    http_options=types.HttpOptions(api_version="v1beta"),
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to initialize Gemini TTS: {exc}") from exc

            voice_description = (
                f"{self.audio_config.google_tts_voice_name} / "
                f"{self.audio_config.google_tts_language_code}"
            )
            print(
                f"Gemini TTS initialized with key {key_index + 1}/{len(self._keys)}, "
                f"model={self.audio_config.google_tts_model}, "
                f"voice={voice_description}"
            )

        self._key_index = key_index
        self.client = self._clients[key_index]
        return self.client

    def _wait_for_key_cooldown(self, key_index: int) -> None:
        per_key_delay = max(0.0, float(getattr(self.audio_config, "tts_request_delay_seconds", 0.0)))
        if per_key_delay <= 0:
            return

        now = time.monotonic()
        wait_seconds = 0.0

        last_key_time = self._last_used_at.get(key_index)
        if last_key_time is not None:
            remaining_key = per_key_delay - (now - last_key_time)
            if remaining_key > wait_seconds:
                wait_seconds = remaining_key

        if len(self._keys) > 1 and self._last_any_request_at is not None:
            pacing = min(self.MULTI_KEY_PACING_SECONDS, per_key_delay)
            remaining_pacing = pacing - (now - self._last_any_request_at)
            if remaining_pacing > wait_seconds:
                wait_seconds = remaining_pacing

        if wait_seconds > 0:
            time.sleep(wait_seconds)

    def _candidate_key_indices(self) -> list[int]:
        total = len(self._keys)
        return [
            (self._next_key_index + offset) % total
            for offset in range(total)
            if (self._next_key_index + offset) % total not in self._exhausted_keys
        ]

    @staticmethod
    def write_wave_file(
        output_path: Path,
        pcm_bytes: bytes,
        channels: int = 1,
        rate: int = DEFAULT_SAMPLE_RATE,
        sample_width: int = DEFAULT_SAMPLE_WIDTH,
    ) -> str:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(output_path), "wb") as wav_file:
            wav_file.setnchannels(channels)
            wav_file.setsampwidth(sample_width)
            wav_file.setframerate(rate)
            wav_file.writeframes(pcm_bytes)
        return str(output_path)

    def _do_generate(self, text: str, output_file: Path, style_override: str | None = None) -> str:
        style_prompt = (style_override or self.audio_config.google_tts_style_prompt).strip()
        speed_hint = str(getattr(self.audio_config, "google_tts_speed_hint", "") or "").strip()
        combined_style = " ".join(part for part in (style_prompt, speed_hint) if part).strip()
        prompt_prefix = f"[{combined_style}] " if combined_style else ""
        response = self.client.models.generate_content(
            model=self.audio_config.google_tts_model,
            contents=prompt_prefix + text.strip(),
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    language_code=self.audio_config.google_tts_language_code,
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=self.audio_config.google_tts_voice_name,
                        )
                    ),
                ),
            ),
        )

        try:
            pcm_data = response.candidates[0].content.parts[0].inline_data.data
        except (AttributeError, IndexError, TypeError) as exc:
            raise RuntimeError("Gemini TTS returned no audio data.") from exc

        if not pcm_data:
            raise RuntimeError("Gemini TTS returned empty audio data.")

        return self.write_wave_file(output_file, pcm_data)

    def generate(self, text: str, output_path: str, style_override: str | None = None) -> str:
        """Generate speech audio with active round-robin key rotation and failover."""
        output_file = Path(output_path)
        if not text or not text.strip():
            silence = b"\x00" * (self.DEFAULT_SAMPLE_RATE // 2 * self.DEFAULT_SAMPLE_WIDTH)
            return self.write_wave_file(output_file, silence)

        candidates = self._candidate_key_indices()
        if not candidates:
            raise RuntimeError(f"All {len(self._keys)} Gemini API key(s) exhausted.")

        last_exc = None
        for key_index in candidates:
            self._get_or_init_client(key_index)
            self._wait_for_key_cooldown(key_index)
            try:
                result = self._do_generate(text, output_file, style_override=style_override)
                now = time.monotonic()
                self._last_used_at[key_index] = now
                self._last_any_request_at = now
                self._next_key_index = (key_index + 1) % len(self._keys)
                return result
            except Exception as exc:
                print(f"[TTS] Key {key_index + 1}/{len(self._keys)} failed: {exc}")
                last_exc = exc
                self._exhausted_keys.add(key_index)
                self._next_key_index = (key_index + 1) % len(self._keys)

        raise RuntimeError(
            f"All {len(self._keys)} Gemini API key(s) exhausted. Last error: {last_exc}"
        ) from last_exc


def generate_dry_run_wav(text: str, output_path: str | Path, min_seconds: float = 3.0) -> str:
    """Create a lightweight local silent WAV with realistic duration for zero-API dry-run renders."""
    # ~4.5 Traditional Chinese spoken units per second at 1.0x documentary speed
    chars = max(1, len(text.strip()))
    duration = max(min_seconds, min(22.0, chars / 4.5))
    sample_rate = TTSGenerator.DEFAULT_SAMPLE_RATE
    total_samples = int(round(duration * sample_rate))
    pcm = b"\x00\x00" * total_samples
    return TTSGenerator.write_wave_file(Path(output_path), pcm, rate=sample_rate)
