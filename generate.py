#!/usr/bin/env python3
"""News Video Generator CLI entry point (all temp/cache pinned to D: workspace)."""
import sys

from src.runtime import configure_local_temp_env

configure_local_temp_env()

from src.cli import main  # noqa: E402


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

if __name__ == "__main__":
    sys.exit(main())
