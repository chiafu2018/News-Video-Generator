"""Gemini TTS generator supporting Gemini 3.8 Interactions + Voice Design & multi-key failover."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import time
import wave

from google import genai
from google.genai import types

from src.config import AudioConfig


class TTSGenerator:
    """
    Generate speech audio from text using Gemini TTS.

    - For Gemini 3.8+ (`gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts`):
      Uses the modern Interactions API (`client.interactions.create`) with optional
      Voice Design (`voices.create`, cached per API key + prompt in `work/voice_design_cache.json`).
      When Voice Design is enabled, sticks to one healthy primary key per episode so vocal timbre
      stays 100% consistent across all segments, failing over automatically on quota/errors.
    - For legacy preview models (`gemini-2.5-*`, `gemini-3.1-*`):
      Uses `client.models.generate_content` with round-robin multi-key rotation.
    """

    DEFAULT_SAMPLE_RATE = 24000
    DEFAULT_SAMPLE_WIDTH = 2
    MULTI_KEY_PACING_SECONDS = 2.0

    def __init__(self, audio_config: AudioConfig, api_config=None, cache_dir: str | Path = "work"):
        self.audio_config = audio_config
        self.api_config = api_config
        self.cache_path = Path(cache_dir) / "voice_design_cache.json"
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

        self._voice_cache: dict[str, str] = self._load_voice_cache()
        self._key_index = 0
        self._next_key_index = self._pick_initial_key_index()
        self._clients: dict[int, genai.Client] = {}
        self._exhausted_keys: set[int] = set()
        self._last_used_at: dict[int, float] = {}
        self._last_any_request_at: float | None = None

        self.client = self._get_or_init_client(self._next_key_index)

    def _is_interactions_model(self) -> bool:
        model = str(self.audio_config.google_tts_model or "").lower()
        return "3.8" in model or "tts-2" in model

    def _uses_voice_design(self) -> bool:
        return (
            self._is_interactions_model()
            and bool(getattr(self.audio_config, "google_tts_voice_design_enabled", False))
            and bool(str(getattr(self.audio_config, "google_tts_voice_design_prompt", "") or "").strip())
            and not bool(str(getattr(self.audio_config, "google_tts_voice_id", "") or "").strip())
        )

    def _voice_cache_key(self, key_index: int) -> str:
        k_hash = hashlib.sha256(self._keys[key_index].encode("utf-8")).hexdigest()[:16]
        prompt_blob = (
            f"{self.audio_config.google_tts_model}|"
            f"{self.audio_config.google_tts_language_code}|"
            f"{self.audio_config.google_tts_voice_design_gender}|"
            f"{self.audio_config.google_tts_voice_design_prompt}"
        )
        p_hash = hashlib.sha256(prompt_blob.encode("utf-8")).hexdigest()[:16]
        return f"{k_hash}:{p_hash}"

    def _load_voice_cache(self) -> dict[str, str]:
        if not self.cache_path.is_file():
            return {}
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_voice_cache(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(self._voice_cache, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _pick_initial_key_index(self) -> int:
        """Prefer a key that already has a cached Voice Design ID for the active prompt."""
        if self._uses_voice_design():
            for idx in range(len(self._keys)):
                if self._voice_cache_key(idx) in self._voice_cache:
                    return idx
        return 0

    def _get_or_init_client(self, key_index: int) -> genai.Client:
        if key_index not in self._clients:
            try:
                self._clients[key_index] = genai.Client(
                    api_key=self._keys[key_index],
                    http_options=types.HttpOptions(
                        api_version="v1beta",
                        timeout=45_000,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to initialize Gemini TTS: {exc}") from exc

            if self._uses_voice_design():
                mode_label = f"VoiceDesign({self.audio_config.google_tts_voice_design_display_name})"
            elif getattr(self.audio_config, "google_tts_voice_id", ""):
                mode_label = self.audio_config.google_tts_voice_id
            else:
                mode_label = self.audio_config.google_tts_voice_name

            print(
                f"Gemini TTS initialized with key {key_index + 1}/{len(self._keys)}, "
                f"model={self.audio_config.google_tts_model}, "
                f"voice={mode_label} / {self.audio_config.google_tts_language_code}"
            )

        self._key_index = key_index
        self.client = self._clients[key_index]
        return self.client

    def _resolve_voice_for_key(self, key_index: int) -> str:
        explicit_id = str(getattr(self.audio_config, "google_tts_voice_id", "") or "").strip()
        if explicit_id:
            return explicit_id

        if not self._uses_voice_design():
            return self.audio_config.google_tts_voice_name

        cache_key = self._voice_cache_key(key_index)
        cached_id = self._voice_cache.get(cache_key)
        if cached_id:
            return cached_id

        client = self._get_or_init_client(key_index)
        created = client.voices.create(
            store=True,
            voice={
                "model": self.audio_config.google_tts_model,
                "type": "prompted",
                "display_name": self.audio_config.google_tts_voice_design_display_name,
                "gender": self.audio_config.google_tts_voice_design_gender,
                "language_code": self.audio_config.google_tts_language_code,
                "prompted": {"input": self.audio_config.google_tts_voice_design_prompt},
            },
        )
        voice_id = str(created.id)
        self._voice_cache[cache_key] = voice_id
        self._save_voice_cache()
        print(f"  [TTS][VOICE_DESIGN] Provisioned persistent voice {voice_id} on key {key_index + 1}")
        return voice_id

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
        # If bytes already contain a full RIFF/WAVE container (e.g. Gemini 3.8 Interactions API), write directly
        if pcm_bytes[:4] == b"RIFF" and pcm_bytes[8:12] == b"WAVE":
            output_path.write_bytes(pcm_bytes)
            return str(output_path)
        with wave.open(str(output_path), "wb") as wav_file:
            wav_file.setnchannels(channels)
            wav_file.setsampwidth(sample_width)
            wav_file.setframerate(rate)
            wav_file.writeframes(pcm_bytes)
        return str(output_path)

    def _do_generate(self, text: str, output_file: Path, style_override: str | None = None) -> str:
        if self._is_interactions_model():
            return self._do_generate_interactions(text, output_file, style_override=style_override)
        return self._do_generate_legacy(text, output_file, style_override=style_override)

    def _do_generate_interactions(
        self,
        text: str,
        output_file: Path,
        style_override: str | None = None,
    ) -> str:
        voice_ref = self._resolve_voice_for_key(self._key_index)
        style = (
            style_override.strip()
            if style_override is not None
            else str(self.audio_config.google_tts_style_prompt or "").strip()
        )
        content_item: dict = {"type": "text", "text": text.strip()}
        if style:
            content_item["annotations"] = [{"type": "speech_metadata", "style": style}]

        interaction = self.client.interactions.create(
            model=self.audio_config.google_tts_model,
            input=[{"type": "user_input", "content": [content_item]}],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": voice_ref}]},
        )
        audio_block = getattr(interaction, "output_audio", None)
        b64_data = getattr(audio_block, "data", None) if audio_block is not None else None
        if not b64_data:
            raise RuntimeError("Gemini 3.8 TTS returned empty audio data.")

        wav_bytes = base64.b64decode(b64_data) if isinstance(b64_data, str) else bytes(b64_data)
        return self.write_wave_file(output_file, wav_bytes)

    def _do_generate_legacy(
        self,
        text: str,
        output_file: Path,
        style_override: str | None = None,
    ) -> str:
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
        """Generate speech audio with sticky Voice Design consistency or round-robin rotation."""
        output_file = Path(output_path)
        if not text or not text.strip():
            silence = b"\x00" * (self.DEFAULT_SAMPLE_RATE // 2 * self.DEFAULT_SAMPLE_WIDTH)
            return self.write_wave_file(output_file, silence)

        candidates = self._candidate_key_indices()
        if not candidates:
            raise RuntimeError(f"All {len(self._keys)} Gemini API key(s) exhausted.")

        sticky_key = self._uses_voice_design() or bool(getattr(self.audio_config, "google_tts_voice_id", ""))
        last_exc = None
        for key_index in candidates:
            self._get_or_init_client(key_index)
            self._wait_for_key_cooldown(key_index)
            try:
                result = self._do_generate(text, output_file, style_override=style_override)
                now = time.monotonic()
                self._last_used_at[key_index] = now
                self._last_any_request_at = now
                # Keep same voice_id key for entire episode when using Voice Design; rotate otherwise
                self._next_key_index = key_index if sticky_key else (key_index + 1) % len(self._keys)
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
    # ~5.4 Traditional Chinese spoken units per second at 1.08x B2-A conversational speed
    chars = max(1, len(text.strip()))
    duration = max(min_seconds, min(22.0, chars / 5.4))
    sample_rate = TTSGenerator.DEFAULT_SAMPLE_RATE
    total_samples = int(round(duration * sample_rate))
    pcm = b"\x00\x00" * total_samples
    return TTSGenerator.write_wave_file(Path(output_path), pcm, rate=sample_rate)
