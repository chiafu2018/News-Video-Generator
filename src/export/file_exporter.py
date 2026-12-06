"""Export final MP4, normalized script JSON, YouTube SRT subtitles, and chapter timestamps."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
from typing import Any, Dict, List


class FileExporter:
    def export(
        self,
        video_path: str | Path,
        script: Dict[str, Any],
        output_dir: str | Path,
        filename: str,
        srt_path: str | Path | None = None,
        chapters: List[tuple[float, str]] | None = None,
        thumbnail_path: str | Path | None = None,
    ) -> Dict[str, str]:
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        clean_name = self._sanitize_filename(filename)

        video_dest = out_dir / f"{clean_name}.mp4"
        shutil.copy2(video_path, video_dest)

        script_dest = out_dir / f"{clean_name}_script.json"
        with open(script_dest, "w", encoding="utf-8") as handle:
            json.dump(script, handle, indent=2, ensure_ascii=False)

        result: Dict[str, str] = {
            "video": str(video_dest),
            "script": str(script_dest),
        }

        if srt_path and Path(srt_path).is_file():
            srt_dest = out_dir / f"{clean_name}.srt"
            shutil.copy2(srt_path, srt_dest)
            result["srt"] = str(srt_dest)

        if chapters:
            chapters_dest = out_dir / f"{clean_name}_chapters.txt"
            lines = [f"{self._format_yt_time(ts)} {label}" for ts, label in chapters]
            chapters_dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
            result["chapters"] = str(chapters_dest)

        if thumbnail_path and Path(thumbnail_path).is_file():
            thumb_src = Path(thumbnail_path)
            thumb_ext = thumb_src.suffix.lower() or ".jpg"
            thumb_dest = out_dir / f"{clean_name}_thumbnail{thumb_ext}"
            shutil.copy2(thumb_src, thumb_dest)
            result["thumbnail"] = str(thumb_dest)

        return result

    @staticmethod
    def _format_yt_time(seconds: float) -> str:
        total = max(0, int(seconds))
        hours, rem = divmod(total, 3600)
        minutes, secs = divmod(rem, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        clean = filename.lower().replace(" ", "_")
        allowed = set("abcdefghijklmnopqrstuvwxyz0123456789_-")
        clean = "".join(c if c in allowed else "_" for c in clean)
        while "__" in clean:
            clean = clean.replace("__", "_")
        return clean.strip("_") or "documentary"
