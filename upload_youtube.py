#!/usr/bin/env python3
"""CLI entry point for uploading rendered videos to YouTube via official Data API v3."""
from __future__ import annotations

import sys

from src.runtime import configure_local_temp_env

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

configure_local_temp_env()

from src.export.youtube_uploader import main


if __name__ == "__main__":
    raise SystemExit(main())
