"""Stage and per-clip SHA256 checkpointing for resumable long-form renders."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


STAGE_ORDER = ["script", "tts", "clips", "subtitles", "render", "export"]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def hash_json(data: Any) -> str:
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_signature(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "path": str(path.resolve()),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def build_run_identity(topic: str, config: Any, dry_run: bool = False) -> dict[str, Any]:
    return {
        "topic": topic,
        "dry_run": bool(dry_run),
        "audio": {
            "model": config.audio.google_tts_model,
            "language_code": config.audio.google_tts_language_code,
            "voice_name": config.audio.google_tts_voice_name,
            "voice_design_enabled": config.audio.google_tts_voice_design_enabled,
            "voice_design_prompt": config.audio.google_tts_voice_design_prompt,
            "voice_id": config.audio.google_tts_voice_id,
            "style_prompt": config.audio.google_tts_style_prompt,
            "speed_hint": config.audio.google_tts_speed_hint,
            "narration_tempo": config.audio.narration_tempo,
        },
        "video": {
            "fps": config.video.fps,
            "resolution": config.video.resolution,
        },
    }


def create_checkpoint(identity: dict[str, Any]) -> dict[str, Any]:
    return {
        "version": 2,
        "run_identity": identity,
        "fingerprints": {},
        "stages": {},
        "clip_fingerprints": {},
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
        "last_error": None,
    }


def load_checkpoint(work_dir: Path) -> dict[str, Any] | None:
    checkpoint_path = work_dir / "checkpoint.json"
    if not checkpoint_path.exists():
        return None
    try:
        with open(checkpoint_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def save_checkpoint(work_dir: Path, checkpoint: dict[str, Any]) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    checkpoint["updated_at"] = _utc_now()
    checkpoint_path = work_dir / "checkpoint.json"
    tmp_path = work_dir / "checkpoint.json.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(checkpoint, handle, indent=2, ensure_ascii=False)
    tmp_path.replace(checkpoint_path)


def identity_matches(candidate: dict[str, Any], identity: dict[str, Any]) -> bool:
    return candidate.get("run_identity") == identity


def find_latest_checkpoint(
    work_root: Path,
    identity: dict[str, Any],
) -> tuple[Path | None, dict[str, Any] | None]:
    if not work_root.exists():
        return None, None

    candidates = sorted(
        [path for path in work_root.iterdir() if path.is_dir() and path.name.startswith("doc_")],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for work_dir in candidates:
        checkpoint = load_checkpoint(work_dir)
        if checkpoint and identity_matches(checkpoint, identity):
            return work_dir, checkpoint
    return None, None


def mark_stage_success(
    checkpoint: dict[str, Any],
    stage_name: str,
    fingerprint: str,
    artifacts: dict[str, Any] | None = None,
    reused: bool = False,
) -> None:
    checkpoint.setdefault("fingerprints", {})[stage_name] = fingerprint
    checkpoint.setdefault("stages", {})[stage_name] = {
        "status": "success",
        "fingerprint": fingerprint,
        "artifacts": artifacts or {},
        "reused": reused,
        "updated_at": _utc_now(),
    }
    checkpoint["last_error"] = None


def mark_stage_failed(checkpoint: dict[str, Any], stage_name: str, message: str) -> None:
    checkpoint.setdefault("stages", {})[stage_name] = {
        "status": "failed",
        "message": message,
        "updated_at": _utc_now(),
    }
    checkpoint["last_error"] = {
        "stage": stage_name,
        "message": message,
        "updated_at": _utc_now(),
    }


def can_reuse_stage(
    checkpoint: dict[str, Any],
    stage_name: str,
    expected_fingerprint: str,
    required_artifacts: list[Path],
) -> tuple[bool, str]:
    stage = checkpoint.get("stages", {}).get(stage_name, {})
    if stage.get("status") != "success":
        return False, "stage_missing_or_failed"
    previous = checkpoint.get("fingerprints", {}).get(stage_name)
    if previous != expected_fingerprint:
        return False, "fingerprint_mismatch"
    for artifact in required_artifacts:
        if not artifact.exists() or artifact.stat().st_size == 0:
            return False, f"missing_artifact:{artifact.name}"
    return True, "ok"


def invalidate_downstream(checkpoint: dict[str, Any], stage_name: str) -> None:
    if stage_name not in STAGE_ORDER:
        return
    start = STAGE_ORDER.index(stage_name)
    for downstream in STAGE_ORDER[start:]:
        checkpoint.get("stages", {}).pop(downstream, None)
        checkpoint.get("fingerprints", {}).pop(downstream, None)
