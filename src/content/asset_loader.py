"""Local image asset resolver across bundle, local assets_library, and shared Shorts library."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from src.pipeline.checkpoint import file_signature


SUPPORTED_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
IMAGE_VISUAL_TYPES = ("image_ken_burns", "portrait_split")


class LocalAssetResolver:
    """Resolve local image paths referenced by image_ken_burns and portrait_split segments."""

    def __init__(
        self,
        assets_library_dir: Path | str | None = None,
        shared_assets_library_dir: Path | str | None = None,
    ):
        self.library_dirs: List[Path] = []
        for raw_dir in (assets_library_dir, shared_assets_library_dir):
            if raw_dir:
                path = Path(raw_dir)
                if path not in self.library_dirs:
                    self.library_dirs.append(path)

    def resolve_image_path(self, asset_ref: str, bundle_dir: Path) -> Path:
        ref = str(asset_ref or "").strip()
        if not ref:
            raise FileNotFoundError("Empty image asset reference")

        raw_path = Path(ref)
        candidates: List[Path] = []

        # 1. Exact path (absolute or relative to cwd)
        candidates.extend(_expand_image_candidates(raw_path))
        # 2. Inside bundle directory
        if not raw_path.is_absolute():
            candidates.extend(_expand_image_candidates(bundle_dir / raw_path))
        # 3. Inside local assets_library and shared Shorts assets_library
        if not raw_path.is_absolute():
            for lib_dir in self.library_dirs:
                candidates.extend(_expand_image_candidates(lib_dir / raw_path))

        seen: set[str] = set()
        for candidate in candidates:
            key = str(candidate)
            if key in seen:
                continue
            seen.add(key)
            if candidate.is_file():
                return candidate.resolve()

        searched = ", ".join(str(d) for d in [bundle_dir, *self.library_dirs])
        raise FileNotFoundError(
            f"Missing local image asset {ref!r}. Searched in: {searched}"
        )

    def resolve_segment_asset(self, segment: Dict[str, Any], bundle_dir: Path) -> Path | None:
        visual = segment.get("visual", {})
        vtype = visual.get("type", "")
        if vtype not in IMAGE_VISUAL_TYPES:
            return None
        asset_ref = visual.get("asset_file") or segment.get("source_asset")
        if not asset_ref:
            raise FileNotFoundError(
                f"Segment {segment.get('id')} ({vtype}) requires 'asset_file'"
            )
        return self.resolve_image_path(str(asset_ref), bundle_dir)

    def collect_signatures(self, script: Dict[str, Any], bundle_dir: Path) -> Dict[str, Any]:
        sigs: Dict[str, Any] = {}
        for segment in script.get("segments", []):
            resolved = self.resolve_segment_asset(segment, bundle_dir)
            if resolved is not None:
                sigs[segment["id"]] = file_signature(resolved)
        return sigs


def _expand_image_candidates(base_path: Path) -> List[Path]:
    if base_path.suffix:
        return [base_path]
    return [base_path.with_suffix(ext) for ext in SUPPORTED_IMAGE_EXTENSIONS]
