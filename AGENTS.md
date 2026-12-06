# Repository Guidelines

## Purpose
This repository generates 16:9 horizontal (1920x1080) long-form financial documentary videos (5–8 minutes) using an **Agent + Python hybrid workflow** optimized for:
1. **#1 人物風暴深度拆解** (Johnny Harris / Vox × Taiwan Finance 5-Act Documentary)
2. **#3 「如果…」極端情境沙盤推演** (Evergreen What-If 3-Scenario Stress Test)

## Hard Rules
- **D: Drive Only**: Keep all `.venv`, `.uv-cache`, temp files (`TEMP`/`TMP`/`MPLCONFIGDIR`), generated images, working clips, audio, and exported videos strictly inside `D:\News-Video-Generator`. Never leave generated images or temp media on `C:`.
- **No Local GPU Image Generation**: Never use RTX 3070 for SDXL/FLUX/local AI image generation. Use 3070 strictly for FFmpeg hardware encoding (`h264_nvenc`, with automatic fast `libx264` fallback).
- **TTS-API-Only Python Boundary**: The Python pipeline (`generate.py`) ONLY calls the Gemini TTS API (multi-key round-robin). All research, fact-checking, scriptwriting, structured graphic specs, semantic subtitles, and 6–8 editorial illustrations are produced by the Agent (`.agents/skills/long-form-finance-video/SKILL.md`).
- **Mandatory Pre-Upload Human Review Gate**: **NEVER** upload any video or thumbnail to YouTube automatically after rendering. Always generate the 1280×720 high-CTR cover thumbnail (`output/<name>_thumbnail.jpg`, long-form 16:9 only; Shorts do not need custom thumbnails), present the rendered `.mp4`, thumbnail, proposed title, description, chapters, tags, and `--dry-run` preview to the user first, and wait for explicit user approval ("審片通過／確認上傳") before running `upload_youtube.py --confirm-upload`.

## Project Layout
- `generate.py`: CLI entry point (also pins `TEMP`/`TMP`/`MPLCONFIGDIR` to `D:\News-Video-Generator\work\.tmp`).
- `src/cli.py`: pipeline orchestration, storyboard preview, dry-run render mode, and stage/clip checkpointing.
- `src/config.py`: YAML-backed configuration supporting 7+ Gemini TTS keys, D-drive paths, shared Shorts asset library, and NVENC/x264 encoding settings.
- `src/content/script_loader.py`: 16:9 documentary script & visual scene schema validator.
- `src/content/asset_loader.py`: local image resolver (bundle -> `assets_library/` -> optional `shared_assets_library_dir`).
- `src/graphics/`: 16:9 programmatic motion-graphic scene renderers (chapter cards, newspaper highlighter, timeline, dynamic Matplotlib charts, causal flow, 3-scenario matrix, portrait split-screen, Ken Burns hero illustration) + 1280×720 high-CTR YouTube thumbnail generator (`thumbnail.py`).
- `src/production/`: Gemini multi-key TTS (`tts_generator.py`), SRT + ASS subtitle generator (`subtitle_renderer.py`), audio/SFX/multi-mood BGM mixer (`audio_engine.py`), direct FFmpeg NVENC/libass video engine (`video_engine.py`), and pre-render storyboard sheet (`storyboard.py`).
- `src/pipeline/checkpoint.py`: SHA256 stage & per-clip checkpointing.
- `src/export/file_exporter.py`: final MP4, script JSON, SRT, and YouTube chapter markers exporter.
- `upload_youtube.py` & `src/export/youtube_uploader.py`: official YouTube Data API v3 uploader with `--dry-run` preview and mandatory `--confirm-upload` review gate.
- `.agents/skills/long-form-finance-video/SKILL.md`: reusable two-stage Agent workflow.

## Commands
Always set `UV_CACHE_DIR=D:\News-Video-Generator\.uv-cache` when installing/syncing packages so C: drive stays clean:
```powershell
$env:UV_CACHE_DIR = "D:\News-Video-Generator\.uv-cache"
uv sync
uv run generate.py --content "content/demo_tsmc_storm" --preview-storyboard
uv run generate.py --content "content/demo_tsmc_storm" --dry-run --output demo_preview
uv run generate.py --content "content/<bundle>" --output "<name>"
uv run pytest -q
```
