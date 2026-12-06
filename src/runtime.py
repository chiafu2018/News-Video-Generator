"""Runtime environment helpers keeping all temp/cache writes strictly on the D: workspace."""
from __future__ import annotations

import os
from pathlib import Path


def configure_local_temp_env(project_root: Path | str | None = None, temp_rel: str = "work/.tmp") -> Path:
    """Redirect TEMP, TMP, and Matplotlib config caches inside the workspace (D: drive)."""
    root = Path(project_root).resolve() if project_root else Path(__file__).resolve().parent.parent
    tmp_dir = Path(temp_rel)
    if not tmp_dir.is_absolute():
        tmp_dir = (root / tmp_dir).resolve()
    tmp_dir.mkdir(parents=True, exist_ok=True)

    mpl_dir = tmp_dir / "matplotlib"
    mpl_dir.mkdir(parents=True, exist_ok=True)

    os.environ["TEMP"] = str(tmp_dir)
    os.environ["TMP"] = str(tmp_dir)
    os.environ["TMPDIR"] = str(tmp_dir)
    os.environ["MPLCONFIGDIR"] = str(mpl_dir)
    return tmp_dir
