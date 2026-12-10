"""Focused unit tests for the 16:9 long-form financial documentary pipeline."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
import pytest

from src.config import Config
from src.content.script_loader import validate_and_normalize_script
from src.export.youtube_uploader import (
    build_youtube_metadata,
    estimate_quota_units,
    main as youtube_upload_main,
    prepare_thumbnail_file,
    resolve_episode_files,
)
from src.graphics.scenes import build_segment_xfade_stages, render_segment_preview_frame
from src.graphics.thumbnail import render_youtube_thumbnail
from src.production.audio_engine import (
    build_master_audio,
    get_audio_duration,
    normalize_wav_file,
    synthesize_sfx_wav,
)
from src.production.subtitle_renderer import SubtitleRenderer, strip_subtitle_markup
from src.production.tts_generator import generate_dry_run_wav
from src.runtime import configure_local_temp_env


def test_runtime_temp_env_stays_in_workspace(tmp_path: Path):
    resolved = configure_local_temp_env(project_root=tmp_path, temp_rel="work/.tmp")
    assert resolved.exists()
    assert str(tmp_path.resolve()) in str(resolved)


def test_config_parses_seven_gemini_keys(tmp_path: Path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "\n".join(
            [
                "api:",
                "  google_gemini_key_1: k1",
                "  google_gemini_key_2: k2",
                "  google_gemini_key_7: k7",
                "video:",
                "  resolution: [1920, 1080]",
                "  codec: auto",
            ]
        ),
        encoding="utf-8",
    )
    cfg = Config(str(cfg_file))
    assert cfg.api.google_gemini_keys == ["k1", "k2", "k7"]
    assert cfg.video.resolution == [1920, 1080]
    assert cfg.video.codec == "auto"


def test_script_loader_validates_all_visual_types():
    demo_path = Path(__file__).resolve().parent.parent / "content" / "demo_tsmc_storm" / "metadata.json"
    raw = json.loads(demo_path.read_text(encoding="utf-8"))
    normalized = validate_and_normalize_script(raw)
    assert len(normalized["segments"]) == 8
    types = {seg["visual"]["type"] for seg in normalized["segments"]}
    assert {
        "image_ken_burns",
        "portrait_split",
        "chapter_card",
        "newspaper_highlight",
        "timeline",
        "data_chart",
        "causal_flow",
        "scenario_matrix",
    }.issubset(types)


def test_script_loader_rejects_invalid_visual_type():
    with pytest.raises(ValueError, match="visual.type"):
        validate_and_normalize_script(
            {
                "segments": [
                    {
                        "narration": "測試旁白",
                        "visual": {"type": "unsupported_scene"},
                    }
                ]
            }
        )


def test_subtitle_renderer_writes_clean_srt_and_styled_ass(tmp_path: Path):
    renderer = SubtitleRenderer(resolution=(1920, 1080))
    srt_path = tmp_path / "sub.srt"
    ass_path = tmp_path / "sub.ass"
    renderer.generate_files(
        [
            {
                "start_time": 0.0,
                "end_time": 4.0,
                "text": "台積電營收創新高但關稅風險上升",
                "subtitles": [
                    ["台積電營收 **創歷史新高**", "但關稅風險 !!急遽上升!!"],
                ],
            }
        ],
        srt_path,
        ass_path,
    )

    srt_text = srt_path.read_text(encoding="utf-8")
    ass_text = ass_path.read_text(encoding="utf-8-sig")

    assert "**" not in srt_text
    assert "!!" not in srt_text
    assert "創歷史新高" in srt_text
    assert strip_subtitle_markup("**黃金**與!!警示!!") == "黃金與警示"
    assert r"{\c&H004FD5FF&}創歷史新高" in ass_text
    assert r"{\c&H006B6BFF&}急遽上升" in ass_text
    assert "WrapStyle: 0" in ass_text
    assert "Style: Default,Microsoft JhengHei,70," in ass_text


def test_default_audio_config_uses_gemini_38_b2a_and_ducked_bgm():
    cfg = Config(allow_missing=True)
    assert cfg.audio.google_tts_model == "gemini-3.8-flash-tts"
    assert cfg.audio.google_tts_language_code == "zh-TW"
    assert cfg.audio.google_tts_voice_design_enabled is True
    assert cfg.audio.google_tts_style_prompt == ""
    assert cfg.audio.narration_tempo == pytest.approx(1.08)
    assert cfg.audio.background_music_volume <= 0.06
    assert cfg.audio.bgm_ducking_enabled is True


def test_programmatic_scene_renderers_produce_1080p_frames(tmp_path: Path):
    sample_img = tmp_path / "portrait.png"
    Image.new("RGB", (1080, 1920), (180, 140, 100)).save(sample_img)

    demo_path = Path(__file__).resolve().parent.parent / "content" / "demo_tsmc_storm" / "metadata.json"
    normalized = validate_and_normalize_script(json.loads(demo_path.read_text(encoding="utf-8")))

    for seg in normalized["segments"]:
        vtype = seg["visual"]["type"]
        img_path = sample_img if vtype in ("image_ken_burns", "portrait_split") else None
        frame = render_segment_preview_frame(seg, resolved_image_path=img_path, size=(1920, 1080))
        assert frame.size == (1920, 1080)
        assert frame.mode == "RGB"


def test_macro_chalkboard_validation_render_and_xfade_stages():
    raw = {
        "segments": [
            {
                "id": "macro_01",
                "chapter": "第二章：總體經濟學小教室",
                "narration": "暫停新聞六十秒，進入總體經濟學小教室。",
                "subtitles": [["暫停新聞 60 秒，進入 **總體經濟學小教室**"]],
                "visual": {
                    "type": "macro_chalkboard",
                    "title": "升息如何傳導到你的荷包？",
                    "formula": "利率 ↑ -> 借貸成本 ↑ -> 消費降溫 -> 通膨 ↓",
                    "steps": [
                        {"step": "STEP 01", "title": "央行升息", "detail": "基準利率拉高", "metric": "信用緊縮", "tone": "yellow"},
                        {"step": "STEP 02", "title": "消費降溫", "detail": "企業與房貸縮手", "metric": "需求放緩", "tone": "sky"},
                        {"step": "STEP 03", "title": "通膨下降", "detail": "物價漲勢趨緩", "metric": "失業微升", "tone": "mint"},
                    ],
                    "takeaway_label": "台灣荷包筆記",
                    "takeaway": "1,500 萬房貸升息 1 碼，月付金多約 2,000 元。",
                },
            }
        ]
    }
    normalized = validate_and_normalize_script(raw)
    seg = normalized["segments"][0]
    assert seg["visual"]["type"] == "macro_chalkboard"

    preview = render_segment_preview_frame(seg, size=(1920, 1080))
    assert preview.size == (1920, 1080)
    assert preview.mode == "RGB"

    stages, transition, xf_dur = build_segment_xfade_stages(seg, duration=14.0, size=(1920, 1080))
    assert transition == "wiperight"
    assert len(stages) == 4  # 3 steps + final takeaway note
    assert xf_dur > 0


def test_audio_sfx_and_normalization(tmp_path: Path):
    chime = tmp_path / "chime.wav"
    synthesize_sfx_wav("chime", chime)
    assert get_audio_duration(chime) > 1.0

    norm = tmp_path / "chime_norm.wav"
    normalize_wav_file(chime, norm)
    assert norm.exists() and norm.stat().st_size > 0

    fast = tmp_path / "chime_fast.wav"
    normalize_wav_file(chime, fast, tempo=1.25)
    assert get_audio_duration(fast) < get_audio_duration(chime) * 0.9

    bgm_dir = tmp_path / "music"
    bgm_dir.mkdir()
    synthesize_sfx_wav("chime", bgm_dir / "music.wav")
    master = tmp_path / "master.m4a"
    build_master_audio(
        timeline_entries=[
            {
                "id": "001",
                "start_time": 0.0,
                "duration": 2.0,
                "audio_start": 0.05,
                "normalized_audio_path": str(norm),
                "sfx": "chime",
            }
        ],
        total_duration=2.0,
        output_path=master,
        sfx_dir=tmp_path / "sfx",
        music_dirs=[bgm_dir],
        bgm_volume=0.045,
        sfx_volume=0.18,
        bgm_ducking=True,
    )
    assert master.exists() and master.stat().st_size > 0

    dry = tmp_path / "dry.wav"
    generate_dry_run_wav("這是一段用來測試長度的繁體中文旁白示範文字", dry)
    assert get_audio_duration(dry) >= 3.0


def test_youtube_metadata_builder_and_review_gate(tmp_path: Path, monkeypatch):
    fake_mp4 = tmp_path / "ep01.mp4"
    fake_mp4.write_bytes(b"fake-mp4-data")
    fake_srt = tmp_path / "ep01.srt"
    fake_srt.write_text("1\n00:00:00,000 --> 00:00:02,000\n測試字幕\n", encoding="utf-8")

    meta = build_youtube_metadata(
        video_path=fake_mp4,
        script_data={
            "title": "輝達財報遲交風暴：黃仁勳與台灣 AI 供應鏈全解析",
            "subtitle": "六分鐘看懂事件時間軸與台積電關鍵防線",
            "tags": ["輝達", "台積電", "輝達", "0050"],
        },
        chapters_text="00:45 第一章：時間軸\n02:10 第二章：台股衝擊\n",
        privacy="public",
        publish_at="2026-12-07T12:00:00+08:00",
    )
    assert meta["snippet"]["defaultLanguage"] == "zh-TW"
    assert "00:00 開場" in meta["snippet"]["description"]
    assert "00:45 第一章：時間軸" in meta["snippet"]["description"]
    assert meta["status"]["privacyStatus"] == "private"
    assert meta["status"]["publishAt"] == "2026-12-07T12:00:00+08:00"
    assert meta["snippet"]["tags"].count("輝達") == 1
    assert estimate_quota_units(upload_srt=True, upload_thumbnail=True) == 2050

    # Mandatory review gate: without --confirm-upload, OAuth must NEVER be called!
    called = {"auth": False}

    def _forbid_auth(*args, **kwargs):
        called["auth"] = True
        raise AssertionError("OAuth must not run without --confirm-upload")

    monkeypatch.setattr("src.export.youtube_uploader.get_authenticated_service", _forbid_auth)
    rc = youtube_upload_main(["--video", str(fake_mp4)])
    assert rc == 0
    assert called["auth"] is False

    # Thumbnail conversion stays <= 2MB
    big_png = tmp_path / "thumb.png"
    Image.new("RGB", (2560, 1440), (30, 60, 120)).save(big_png)
    ready = prepare_thumbnail_file(big_png, tmp_path / "tmp")
    assert ready.exists()
    assert ready.stat().st_size <= 2 * 1024 * 1024

    # High-CTR 1280x720 thumbnail renderer + auto-discovery + --video-id review gate
    rendered_thumb = render_youtube_thumbnail(
        spec={
            "layout": "portrait_drama",
            "badge": "20年首遲交",
            "headline_top": "黃仁勳260次",
            "headline_bottom": "「我不記得」",
            "sub_pill": "台積電・0050撐得住？",
            "accent": "red",
            "channel_tag": "矽谷看台股",
        },
        image_path=big_png,
        output_path=tmp_path / "ep01_thumbnail.jpg",
    )
    assert rendered_thumb.exists()
    assert rendered_thumb.stat().st_size <= 2 * 1024 * 1024
    with Image.open(rendered_thumb) as im:
        assert im.size == (1280, 720)

    resolved = resolve_episode_files(video=str(fake_mp4))
    assert resolved["thumbnail"] == rendered_thumb

    rc_thumb = youtube_upload_main(["--video-id", "FAKE_ID_123", "--thumbnail", str(rendered_thumb)])
    assert rc_thumb == 0
    assert called["auth"] is False
