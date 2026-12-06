"""Official YouTube Data API v3 uploader with mandatory pre-upload review gate."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys
import time
from typing import Any, Dict, List

from PIL import Image

from src.runtime import configure_local_temp_env


YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_CAPTIONS_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
YOUTUBE_SCOPES = [YOUTUBE_UPLOAD_SCOPE]

DEFAULT_CLIENT_SECRETS = Path("youtube_client_secret.json")
DEFAULT_TOKEN_FILE = Path("youtube_token.json")
DEFAULT_CATEGORY_ID = "27"  # 27 = Education, 25 = News & Politics
MAX_TITLE_CHARS = 100
MAX_DESCRIPTION_CHARS = 5000
MAX_TAGS_TOTAL_CHARS = 480
MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024  # YouTube 2MB thumbnail limit
RETRIABLE_STATUS_CODES = {500, 502, 503, 504}

DEFAULT_DISCLAIMER = (
    "【免責聲明】本影片內容係根據公開市場資訊與財報數據整理分析，"
    "僅供財經知識與研究交流參考，不構成任何投資買賣建議。投資具風險，請獨立審慎評估。"
)


class YouTubeSetupError(Exception):
    """Raised when local YouTube API credentials or input files are missing."""


def resolve_episode_files(
    *,
    video: str | None = None,
    episode: str | None = None,
    output_dir: str | Path = "output",
) -> Dict[str, Path | None]:
    """Resolve MP4, script JSON, SRT subtitles, and YouTube chapters for an episode."""
    if video:
        video_path = Path(video)
    elif episode:
        stem = episode[:-4] if episode.lower().endswith(".mp4") else episode
        video_path = Path(output_dir) / f"{stem}.mp4"
    else:
        raise YouTubeSetupError("請指定 --episode <檔名> 或 --video <mp4 路徑>")

    if not video_path.is_file():
        raise YouTubeSetupError(f"找不到影片檔案：{video_path}")

    parent = video_path.parent
    stem = video_path.stem
    script_path = parent / f"{stem}_script.json"
    chapters_path = parent / f"{stem}_chapters.txt"
    srt_path = parent / f"{stem}.srt"
    thumb_path = None
    for ext in (".jpg", ".jpeg", ".png"):
        cand = parent / f"{stem}_thumbnail{ext}"
        if cand.is_file():
            thumb_path = cand
            break

    return {
        "video": video_path,
        "script": script_path if script_path.is_file() else None,
        "chapters": chapters_path if chapters_path.is_file() else None,
        "srt": srt_path if srt_path.is_file() else None,
        "thumbnail": thumb_path,
    }


def _trim_title(title: str) -> str:
    clean = " ".join(title.split()).strip()
    if len(clean) <= MAX_TITLE_CHARS:
        return clean
    return clean[: MAX_TITLE_CHARS - 1].rstrip() + "…"


def _sanitize_tags(raw_tags: List[str]) -> List[str]:
    """Deduplicate and enforce YouTube's total tag character budget."""
    seen: set[str] = set()
    cleaned: List[str] = []
    used_chars = 0
    for item in raw_tags:
        tag = " ".join(str(item).replace("<", "").replace(">", "").split()).strip("#, ")
        if not tag:
            continue
        key = tag.lower()
        if key in seen:
            continue
        # YouTube counts comma + quotes overhead roughly as len(tag) + 2
        projected = used_chars + len(tag) + (2 if cleaned else 0)
        if projected > MAX_TAGS_TOTAL_CHARS:
            break
        seen.add(key)
        cleaned.append(tag)
        used_chars = projected
    return cleaned


def _format_chapters_block(chapters_text: str) -> str:
    lines = [line.strip() for line in chapters_text.splitlines() if line.strip()]
    if not lines:
        return ""
    # YouTube requires the first chapter timestamp to start at 00:00
    if not lines[0].startswith("00:00"):
        lines.insert(0, "00:00 開場")
    return "📌 章節時間軸\n" + "\n".join(lines)


def build_youtube_metadata(
    *,
    video_path: Path,
    script_data: Dict[str, Any] | None = None,
    chapters_text: str | None = None,
    title_override: str | None = None,
    description_override: str | None = None,
    tags_override: List[str] | None = None,
    privacy: str = "private",
    category_id: str = DEFAULT_CATEGORY_ID,
    publish_at: str | None = None,
    language: str = "zh-TW",
) -> Dict[str, Any]:
    """Build YouTube Data API v3 `videos.insert` request body."""
    script_data = script_data or {}

    raw_title = (title_override or script_data.get("title") or video_path.stem).strip()
    title = _trim_title(raw_title)

    if description_override is not None:
        description = description_override.strip()
    else:
        parts: List[str] = []
        subtitle = str(script_data.get("subtitle") or "").strip()
        if subtitle:
            parts.append(subtitle)
        elif raw_title:
            parts.append(raw_title)

        # Pull concise readable opening summary (prefer explicit summary or 1:1 subtitles over TTS Chinese digits)
        summary = str(script_data.get("summary") or "").strip()
        if summary and summary not in parts:
            parts.append(summary)
        else:
            segments = script_data.get("segments") or []
            if segments and isinstance(segments, list):
                first_seg = segments[0]
                raw_subs = first_seg.get("subtitles") or []
                if raw_subs:
                    flat_lines: List[str] = []
                    for cue in raw_subs:
                        lines = cue if isinstance(cue, list) else [cue]
                        for line in lines:
                            clean_line = str(line).replace("**", "").replace("!!", "").strip()
                            if clean_line:
                                flat_lines.append(clean_line)
                    readable_hook = "，".join(flat_lines)
                    if readable_hook and readable_hook not in parts:
                        parts.append(readable_hook)
                else:
                    first_narr = str(first_seg.get("narration") or "").strip()
                    if first_narr and first_narr not in parts:
                        parts.append(first_narr)

        if chapters_text:
            chap_block = _format_chapters_block(chapters_text)
            if chap_block:
                parts.append(chap_block)

        parts.append(DEFAULT_DISCLAIMER)
        description = "\n\n".join(parts)

    if len(description) > MAX_DESCRIPTION_CHARS:
        description = description[: MAX_DESCRIPTION_CHARS - 1].rstrip() + "…"

    if tags_override is not None:
        raw_tags = tags_override
    else:
        raw_tags = list(script_data.get("tags") or [])
        series = str(script_data.get("series") or "").strip()
        if series:
            raw_tags.append(series)
        raw_tags.extend(["財經分析", "台股", "美股", "總體經濟", "深度解析"])
    tags = _sanitize_tags(raw_tags)

    resolved_privacy = privacy.lower().strip()
    if resolved_privacy not in {"private", "unlisted", "public"}:
        raise YouTubeSetupError(f"無效的隱私設定：{privacy}（請使用 private / unlisted / public）")

    status_block: Dict[str, Any] = {
        "privacyStatus": "private" if publish_at else resolved_privacy,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at:
        status_block["publishAt"] = publish_at

    return {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": str(category_id),
            "defaultLanguage": language,
            "defaultAudioLanguage": language,
        },
        "status": status_block,
    }


def estimate_quota_units(*, upload_srt: bool = False, upload_thumbnail: bool = False) -> int:
    """Estimate free YouTube Data API v3 quota units for one upload (10,000/day free)."""
    total = 1600  # videos.insert
    if upload_srt:
        total += 400  # captions.insert
    if upload_thumbnail:
        total += 50  # thumbnails.set
    return total


def prepare_thumbnail_file(thumbnail_path: Path, temp_dir: Path) -> Path:
    """Ensure thumbnail fits YouTube's 2MB size cap (convert to JPEG in workspace temp if needed)."""
    if not thumbnail_path.is_file():
        raise YouTubeSetupError(f"找不到縮圖檔案：{thumbnail_path}")
    if thumbnail_path.stat().st_size <= MAX_THUMBNAIL_BYTES and thumbnail_path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
        return thumbnail_path

    temp_dir.mkdir(parents=True, exist_ok=True)
    out_jpg = temp_dir / f"{thumbnail_path.stem}_yt_thumb.jpg"
    with Image.open(thumbnail_path) as img:
        rgb = img.convert("RGB")
        if rgb.width > 1920 or rgb.height > 1080:
            rgb.thumbnail((1920, 1080), Image.Resampling.LANCZOS)
        for quality in (92, 85, 78, 70):
            rgb.save(out_jpg, format="JPEG", quality=quality, optimize=True)
            if out_jpg.stat().st_size <= MAX_THUMBNAIL_BYTES:
                return out_jpg
    return out_jpg


def get_authenticated_service(
    client_secrets_path: Path = DEFAULT_CLIENT_SECRETS,
    token_path: Path = DEFAULT_TOKEN_FILE,
    include_captions_scope: bool = False,
) -> Any:
    """Authenticate via official Google OAuth2 Desktop flow and return an AuthorizedSession."""
    import os

    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
    scopes = [YOUTUBE_UPLOAD_SCOPE, YOUTUBE_CAPTIONS_SCOPE] if include_captions_scope else list(YOUTUBE_SCOPES)
    try:
        from google.auth.transport.requests import AuthorizedSession, Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise YouTubeSetupError(
            "缺少 YouTube OAuth 套件，請先執行：\n"
            '  $env:UV_CACHE_DIR = "D:\\News-Video-Generator\\.uv-cache"\n'
            "  uv sync"
        ) from exc

    creds = None
    if token_path.is_file():
        creds = Credentials.from_authorized_user_file(str(token_path), scopes)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not client_secrets_path.is_file():
                raise YouTubeSetupError(
                    f"找不到 OAuth 憑證檔：{client_secrets_path}\n\n"
                    "請完成一次性設定（約 3 分鐘，免費且不消耗 AI Token）：\n"
                    "  1. 前往 https://console.cloud.google.com/ 啟用「YouTube Data API v3」\n"
                    "  2. 在「OAuth 同意畫面」選 External，並將你的頻道 Gmail 加入 Test users\n"
                    "  3. 在「憑證」建立 OAuth 用戶端 ID（類型選「電腦版應用程式 / Desktop app」）\n"
                    f"  4. 下載 JSON 並存成：{client_secrets_path.resolve()}\n"
                    "  5. 執行：uv run upload_youtube.py --auth-only"
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets_path), scopes)
            creds = flow.run_local_server(port=0, prompt="consent")
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return AuthorizedSession(creds)


def upload_video_resumable(
    session: Any,
    video_path: Path,
    body: Dict[str, Any],
    max_retries: int = 5,
    chunk_size: int = 8 * 1024 * 1024,
) -> Dict[str, Any]:
    """Upload MP4 via official YouTube Data API v3 resumable upload with 8MB chunks."""
    total_size = video_path.stat().st_size
    init_url = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
    init_headers = {
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Length": str(total_size),
        "X-Upload-Content-Type": "video/mp4",
    }
    init_resp = session.post(init_url, headers=init_headers, json=body, timeout=60)
    if init_resp.status_code not in (200, 201):
        raise RuntimeError(f"初始化 YouTube 上傳失敗 (HTTP {init_resp.status_code}): {init_resp.text[:500]}")

    upload_url = init_resp.headers.get("Location")
    if not upload_url:
        raise RuntimeError("YouTube API 未回傳 resumable upload Location header")

    offset = 0
    retry = 0
    with open(video_path, "rb") as handle:
        while offset < total_size:
            handle.seek(offset)
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            end_byte = offset + len(chunk) - 1
            headers = {
                "Content-Length": str(len(chunk)),
                "Content-Type": "video/mp4",
                "Content-Range": f"bytes {offset}-{end_byte}/{total_size}",
            }
            try:
                resp = session.put(upload_url, headers=headers, data=chunk, timeout=180)
            except OSError as err:
                if retry < max_retries:
                    retry += 1
                    sleep_s = (2**retry) + random.uniform(0.5, 1.5)
                    print(f"  [RETRY {retry}/{max_retries}] Network error ({err}), waiting {sleep_s:.1f}s...")
                    time.sleep(sleep_s)
                    continue
                raise

            if resp.status_code in (200, 201):
                result = resp.json()
                print(f"  [UPLOAD] 100% Complete! Video ID: {result.get('id')}", flush=True)
                return result

            if resp.status_code == 308:
                retry = 0
                range_hdr = resp.headers.get("Range")
                if range_hdr and "-" in range_hdr:
                    offset = int(range_hdr.split("-")[-1]) + 1
                else:
                    offset = end_byte + 1
                pct = min(99, int(offset * 100 / max(1, total_size)))
                print(f"  [UPLOAD] {pct}% ({video_path.name})", flush=True)
                continue

            if resp.status_code in RETRIABLE_STATUS_CODES and retry < max_retries:
                retry += 1
                sleep_s = (2**retry) + random.uniform(0.5, 1.5)
                print(f"  [RETRY {retry}/{max_retries}] HTTP {resp.status_code}, waiting {sleep_s:.1f}s...")
                time.sleep(sleep_s)
                continue

            raise RuntimeError(f"YouTube 分段上傳失敗 (HTTP {resp.status_code}): {resp.text[:500]}")

    raise RuntimeError("影片上傳意外提前結束，未收到 YouTube 完成回應")


def upload_captions(
    session: Any,
    video_id: str,
    srt_path: Path,
    language: str = "zh-TW",
    name: str = "繁體中文",
) -> Dict[str, Any]:
    """Attach an SRT caption track via official YouTube Data API v3 multipart upload."""
    boundary = f"yt_caption_{int(time.time() * 1000)}"
    meta_bytes = json.dumps(
        {
            "snippet": {
                "videoId": video_id,
                "language": language,
                "name": name,
                "isDraft": False,
            }
        },
        ensure_ascii=False,
    ).encode("utf-8")
    srt_bytes = srt_path.read_bytes()

    payload = b"".join(
        [
            f"--{boundary}\r\n".encode("ascii"),
            b"Content-Type: application/json; charset=UTF-8\r\n\r\n",
            meta_bytes,
            f"\r\n--{boundary}\r\n".encode("ascii"),
            b"Content-Type: application/octet-stream\r\n\r\n",
            srt_bytes,
            f"\r\n--{boundary}--\r\n".encode("ascii"),
        ]
    )
    url = "https://www.googleapis.com/upload/youtube/v3/captions?uploadType=multipart&part=snippet&sync=false"
    resp = session.post(
        url,
        headers={"Content-Type": f"multipart/related; boundary={boundary}"},
        data=payload,
        timeout=120,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
    return resp.json()


def upload_thumbnail(session: Any, video_id: str, thumbnail_path: Path, temp_dir: Path) -> Dict[str, Any]:
    """Attach a custom thumbnail image (<2MB) via official YouTube Data API v3."""
    ready_thumb = prepare_thumbnail_file(thumbnail_path, temp_dir)
    mime = "image/png" if ready_thumb.suffix.lower() == ".png" else "image/jpeg"
    url = f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={video_id}&uploadType=media"
    resp = session.post(
        url,
        headers={"Content-Type": mime},
        data=ready_thumb.read_bytes(),
        timeout=120,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
    return resp.json()


def print_upload_preview(
    *,
    video_path: Path,
    metadata: Dict[str, Any],
    srt_path: Path | None,
    thumbnail_path: Path | None,
    quota_units: int,
) -> None:
    size_mb = video_path.stat().st_size / (1024 * 1024)
    snippet = metadata["snippet"]
    status = metadata["status"]

    print("=" * 68)
    print("YouTube 上傳前審片預覽 (Pre-Upload Review Preview)")
    print("=" * 68)
    print(f"影片檔案  : {video_path.resolve()} ({size_mb:.1f} MB)")
    print(f"標題      : {snippet['title']}")
    print(f"隱私權限  : {status['privacyStatus']}" + (f" (排程: {status['publishAt']})" if status.get("publishAt") else ""))
    print(f"分類 / 語言: categoryId={snippet['categoryId']} / {snippet['defaultLanguage']}")
    print(f"CC 字幕   : {srt_path.resolve() if srt_path else '不上傳 (.srt skipped)'}")
    print(f"自訂縮圖  : {thumbnail_path.resolve() if thumbnail_path else '使用 YouTube 預設縮圖'}")
    print(f"預估額度  : {quota_units} / 10,000 免費日配額 (不消耗 AI Token)")
    print(f"標籤 ({len(snippet['tags'])}): {', '.join(snippet['tags'])}")
    print("-" * 68)
    print("說明欄預覽：\n")
    print(snippet["description"])
    print("=" * 68)


def main(argv: List[str] | None = None) -> int:
    temp_dir = configure_local_temp_env()

    parser = argparse.ArgumentParser(
        description="Upload rendered 16:9 videos to YouTube via official YouTube Data API v3 (with mandatory review gate)."
    )
    parser.add_argument("--episode", type=str, help="Episode base name under output/, e.g. 2026-12-06_jensen_huang_nvidia_storm")
    parser.add_argument("--video", type=str, help="Explicit path to MP4 file")
    parser.add_argument("--video-id", type=str, help="Attach a reviewed --thumbnail to an already-uploaded YouTube video ID")
    parser.add_argument("--title", type=str, help="Override YouTube video title (<=100 chars)")
    parser.add_argument("--description", type=str, help="Override YouTube description text")
    parser.add_argument("--description-file", type=str, help="Read YouTube description from a UTF-8 text file")
    parser.add_argument("--tags", type=str, help="Comma-separated YouTube tags")
    parser.add_argument(
        "--privacy",
        type=str,
        default="private",
        choices=["private", "unlisted", "public"],
        help="Video visibility (default: private — safest for review & unverified OAuth apps)",
    )
    parser.add_argument("--publish-at", type=str, help="Optional RFC3339 scheduled publish time, e.g. 2026-12-07T12:00:00+08:00")
    parser.add_argument("--category", type=str, default=DEFAULT_CATEGORY_ID, help="YouTube categoryId (27=Education, 25=News)")
    parser.add_argument("--thumbnail", type=str, help="Optional path to custom thumbnail PNG/JPG (auto-discovers <episode>_thumbnail.jpg)")
    parser.add_argument("--no-thumbnail", action="store_true", help="Skip uploading auto-discovered custom thumbnail")
    parser.add_argument(
        "--upload-srt",
        action="store_true",
        help="Also upload companion .srt as a YouTube CC track (requires youtube.force-ssl scope & +400 quota)",
    )
    parser.add_argument("--client-secrets", type=str, default=str(DEFAULT_CLIENT_SECRETS), help="Path to OAuth client_secret JSON")
    parser.add_argument("--token-file", type=str, default=str(DEFAULT_TOKEN_FILE), help="Path to saved OAuth token JSON")
    parser.add_argument("--auth-only", action="store_true", help="Run one-time Google OAuth login and save token without uploading")
    parser.add_argument("--dry-run", action="store_true", help="Preview metadata & quota only without calling YouTube API")
    parser.add_argument(
        "--confirm-upload",
        action="store_true",
        help="Required explicit confirmation flag after human review to actually upload to YouTube",
    )

    args = parser.parse_args(argv)

    try:
        if args.auth_only:
            get_authenticated_service(
                client_secrets_path=Path(args.client_secrets),
                token_path=Path(args.token_file),
                include_captions_scope=bool(args.upload_srt),
            )
            print(f"[OK] Google YouTube OAuth 授權成功！憑證已儲存至：{Path(args.token_file).resolve()}")
            return 0

        if args.video_id:
            if not args.thumbnail:
                raise YouTubeSetupError("使用 --video-id 模式時必須指定 --thumbnail <封面路徑>")
            thumb_file = Path(args.thumbnail)
            if not thumb_file.is_file():
                raise YouTubeSetupError(f"找不到封面檔案：{thumb_file}")
            print("=" * 68)
            print("YouTube 封面更新預覽 (Thumbnail Review Preview)")
            print("=" * 68)
            print(f"目標影片 ID : {args.video_id}")
            print(f"Studio 連結 : https://studio.youtube.com/video/{args.video_id}/edit")
            print(f"自訂封面檔  : {thumb_file.resolve()} ({thumb_file.stat().st_size / 1024:.0f} KB)")
            print("預估額度    : 50 / 10,000 免費日配額 (不消耗 AI Token)")
            print("=" * 68)
            if args.dry_run or not args.confirm_upload:
                print("\n[REVIEW GATE] 目前為封面預覽模式，請審核封面無誤後再加上 --confirm-upload 上傳。")
                return 0
            youtube = get_authenticated_service(
                client_secrets_path=Path(args.client_secrets),
                token_path=Path(args.token_file),
                include_captions_scope=False,
            )
            upload_thumbnail(youtube, args.video_id, thumb_file, temp_dir=temp_dir)
            print(f"[OK] 封面已套用至影片 {args.video_id} (https://studio.youtube.com/video/{args.video_id}/edit)")
            return 0

        files = resolve_episode_files(video=args.video, episode=args.episode)
        video_path = files["video"]
        assert video_path is not None

        script_data = (
            json.loads(files["script"].read_text(encoding="utf-8"))
            if files["script"] is not None
            else {}
        )
        chapters_text = (
            files["chapters"].read_text(encoding="utf-8")
            if files["chapters"] is not None
            else None
        )
        srt_path = files["srt"] if args.upload_srt else None
        if args.no_thumbnail:
            thumbnail_path = None
        elif args.thumbnail:
            thumbnail_path = Path(args.thumbnail)
        else:
            thumbnail_path = files.get("thumbnail")

        desc_override = args.description
        if args.description_file:
            desc_override = Path(args.description_file).read_text(encoding="utf-8")

        tags_override = (
            [t.strip() for t in args.tags.split(",") if t.strip()]
            if args.tags is not None
            else None
        )

        metadata = build_youtube_metadata(
            video_path=video_path,
            script_data=script_data,
            chapters_text=chapters_text,
            title_override=args.title,
            description_override=desc_override,
            tags_override=tags_override,
            privacy=args.privacy,
            category_id=args.category,
            publish_at=args.publish_at,
        )
        quota_units = estimate_quota_units(
            upload_srt=srt_path is not None,
            upload_thumbnail=thumbnail_path is not None,
        )

        print_upload_preview(
            video_path=video_path,
            metadata=metadata,
            srt_path=srt_path,
            thumbnail_path=thumbnail_path,
            quota_units=quota_units,
        )

        if args.dry_run or not args.confirm_upload:
            print(
                "\n[REVIEW GATE] 目前為審片預覽模式，尚未上傳至 YouTube。\n"
                "請先觀看影片並確認上方標題／說明欄／章節無誤後，再加上 --confirm-upload 執行正式上傳。"
            )
            return 0

        youtube = get_authenticated_service(
            client_secrets_path=Path(args.client_secrets),
            token_path=Path(args.token_file),
            include_captions_scope=srt_path is not None,
        )
        print(f"\n[Step 1/3] 開始上傳影片至 YouTube ({metadata['status']['privacyStatus']})...")
        response = upload_video_resumable(youtube, video_path, metadata)
        video_id = response["id"]
        studio_url = f"https://studio.youtube.com/video/{video_id}/edit"
        watch_url = f"https://youtu.be/{video_id}"

        caption_status = "skipped"
        if srt_path is not None:
            print(f"[Step 2/3] 正在掛載繁體中文 CC 字幕：{srt_path.name}...")
            try:
                upload_captions(youtube, video_id, srt_path)
                caption_status = "uploaded"
                print("  [OK] CC 字幕掛載完成")
            except Exception as exc:
                caption_status = f"failed: {exc}"
                print(f"  [WARN] CC 字幕掛載失敗（不影響已上傳影片）：{exc}")

        thumb_status = "skipped"
        if thumbnail_path is not None:
            print(f"[Step 3/3] 正在上傳自訂縮圖：{thumbnail_path.name}...")
            try:
                upload_thumbnail(youtube, video_id, thumbnail_path, temp_dir=temp_dir)
                thumb_status = "uploaded"
                print("  [OK] 自訂縮圖設定完成")
            except Exception as exc:
                thumb_status = f"failed: {exc}"
                print(f"  [WARN] 自訂縮圖上傳失敗（頻道可能尚未完成手機驗證）：{exc}")

        receipt = {
            "uploaded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "video_id": video_id,
            "watch_url": watch_url,
            "studio_url": studio_url,
            "video_file": str(video_path.resolve()),
            "privacy": metadata["status"]["privacyStatus"],
            "caption_status": caption_status,
            "thumbnail_status": thumb_status,
            "estimated_quota_units": quota_units,
            "metadata": metadata,
        }
        receipt_path = video_path.parent / f"{video_path.stem}_youtube_upload.json"
        receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")

        print("\n" + "=" * 68)
        print("YouTube 上傳完成！")
        print(f"YouTube Studio 編輯頁: {studio_url}")
        print(f"影片連結             : {watch_url}")
        print(f"上傳紀錄             : {receipt_path.resolve()}")
        print("=" * 68)
        return 0

    except YouTubeSetupError as exc:
        print(f"\n[YouTube 設定/輸入錯誤]\n{exc}")
        return 1
    except Exception as exc:
        print(f"\n[YouTube 上傳失敗] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
