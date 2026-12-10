---
name: long-form-finance-video
description: >-
  Two-stage Agent + Python workflow to produce crisp, fast-paced 16:9 horizontal
  financial documentary videos (5-8 minutes) for Taiwan & global macro audiences.
  Supports #1 人物風暴深度拆解 (5-Act Johnny Harris / Economist documentary) and
  #3 「如果…」極端情境沙盤推演 (What-If 3-scenario stress test). Enforces
  workspace-local caches/temp files, zero local GPU image generation, quota-saving
  5-8 Google AI Pro 16:9 illustrations paired with native 30fps FFmpeg xfade
  motion graphics, 1:1 verbatim subtitles matching narration, Shorts-grade 1.1x
  energetic TTS pacing, pre-render storyboard verification, and TTS-API-only
  FFmpeg rendering reproducible on any machine.
---

# 16:9 Long-Form Financial Documentary Workflow (Agent + Python Hybrid)

- **Channel Identity**: **矽谷看台股** (`SILICON TO TW`)
- **Official Slogan**: **「不跟風、不猜盤——從矽谷看懂影響你荷包的底層邏輯。」**

Use this skill whenever the user wants to create a **5–8 minute 16:9 horizontal financial documentary** (`#1 人物風暴深度拆解` or `#3 如果…極端情境沙盤推演`) in `News-Video-Generator`. All rules below are designed so **any machine** reproduces the exact same broadcast-grade speed, smoothness, editorial punch, and visual consistency.

---

## Hard Architecture & Cross-Machine Rules (Mandatory)

1. **Workspace-Local Temp & Cache Isolation (Zero System-Drive Bloat)**:
   - Keep `.venv`, `.uv-cache`, temp files (`TEMP`/`TMP`/`MPLCONFIGDIR`), content bundles, generated images, working clips, audio, and exported MP4s strictly inside the repository directory (on Windows machines with a dedicated data drive such as `D:\News-Video-Generator`, keep everything on `D:`).
   - Whenever an image generation tool saves a temporary image outside the repository (e.g., under `.gemini/antigravity/brain/`), immediately convert/move it into `content/<bundle>/` and **delete the external copy**.
   - Always run `uv` with `$env:UV_CACHE_DIR = "<repo>/.uv-cache"` (PowerShell) or `UV_CACHE_DIR="<repo>/.uv-cache"` (bash).

2. **NO Local GPU Image Generation & NO 2.5D Depth Parallax**:
   - NEVER use a local GPU for SDXL/FLUX/Diffusers image generation or local AI video generation, and do NOT apply 2.5D depth parallax warping (which degrades crisp painterly brushstrokes).
   - Visual composition strictly combines:
     - **5–8 Google AI Pro 16:9 editorial illustrations** (single-shot per image, rich *The Economist* / *WSJ* gouache-and-oil painterly daylight style, zero text/watermarks, uncluttered lower 18% foreground for subtitles).
     - **Optional reusable portraits** from `assets_library/people/` (even 9:16 vertical portraits fit cleanly without cropping via `portrait_split`).
     - **Programmatic 16:9 motion graphics** (`chapter_card`, `newspaper_highlight`, `timeline`, `data_chart`, `causal_flow`, `macro_chalkboard`, `scenario_matrix`) for **60–75%** of segments (zero image quota!).

3. **Natural Non-AI Taiwanese Voice (`gemini-3.8-flash-tts` Voice Design `B2-A`), Studio `1.08x` Pacing & Ducked Low BGM (Mandatory)**:
   - Never intentionally slow down narration to pad duration, and **NEVER** use legacy `gemini-3.1-flash-tts-preview` with robotic `"financial explainer style"` / `"Speak 1.1 faster than usual"` text hints (which introduce AI announcer stiffness and metallic cadence).
   - Standard voice & audio pipeline (`example_config.yaml` / `config.py`):
     - `google_tts_model: "gemini-3.8-flash-tts"` via the modern Interactions API (`client.interactions.create`, `v1beta`).
     - `google_tts_voice_design_enabled: true` (`language_code: "zh-TW"`, `gender: "male"`, **B2-A preset**: energetic 29-year-old Taipei tech & finance YouTuber; auto-provisioned & cached per key in `work/voice_design_cache.json`). `TTSGenerator` sticks to **one healthy primary key per episode** so vocal timbre stays 100% identical from 0:00 to the end, falling back cleanly on quota/429.
     - `google_tts_style_prompt: ""` (**B2-A default** — natural spirited energy, zero over-acting; optional **B2-B** warmer chatty alternative: `"lightly upbeat, natural conversational"`).
     - `narration_tempo: 1.08` — pitch-preserving FFmpeg `atempo=1.08` applied during normalization (crisp ~5.7–6.0 chars/sec YouTube rhythm with zero AI speedup warble; clip lengths & 1:1 subtitles measure `norm_wav` for millisecond-exact sync).
     - **Low-Volume Ducked BGM**: `background_music_volume: 0.045` (~24 dB below speech) + `bgm_ducking_enabled: true` (FFmpeg `sidechaincompress` automatically ducks BGM whenever narration speaks and lets it softly breathe during chapter transitions), `sfx_volume: 0.18`.
     - `segment_padding_seconds: 0.22`, `chapter_pause_seconds: 0.45`, silent `chapter_card` duration `2.2–3.2s`.

4. **Jitter-Free 30fps Visual Rendering Standard (Built Into `video_engine.py`)**:
   - `image_ken_burns` MUST use **4x (8K, `7680×4320`) Lanczos supersampling** before FFmpeg `zoompan` so sub-pixel positioning eliminates integer-pixel micro-jitter.
   - All programmatic motion graphics (`chapter_card`, `newspaper_highlight`, `data_chart`, `timeline`, `causal_flow`, `macro_chalkboard`, `scenario_matrix`, `portrait_split`) MUST render via **native FFmpeg true-30fps `xfade`** (`wiperight` / `wipeup` / `fade`) over crisp stage PNGs — never low-fps stepped frame concat.
   - Encoder auto-probes `h264_nvenc` (requires NVIDIA driver 570+ for NVENC API 13.0 on recent FFmpeg builds) and falls back seamlessly to multithreaded `libx264 -preset veryfast -crf 20`.

5. **1:1 Verbatim Subtitles Rule for Long-Form Videos (Mandatory)**:
   - Unlike 60-second Shorts (which may condense captions to highlights), **long-form 16:9 documentaries MUST have 1:1 verbatim subtitles matching the spoken `narration`**.
   - **Zero omitted clauses or paraphrased summaries**: Every single spoken sentence/clause in `narration` must appear in `subtitles` in exact spoken order so viewers listening and reading simultaneously never experience audio-visual mismatch, and YouTube `.srt` indexing captures every keyword.
   - **Allowed display normalization only**: Spoken Chinese numbers written for accurate TTS pronunciation (e.g., `百分之七點八`, `四萬零九百六十三點`, `二零二六年`) SHOULD be displayed cleanly as readable digits in `subtitles` (`7.8%`, `40,963 點`, `2026 年`).
   - **Snappy Cue Rhythm & Large Mobile-Readable Sizing**: `SubtitleRenderer` renders crisp **70px bold (`height * 0.065`)** ASS subtitles at 1080p with generous **6.5% left/right safe margins (`125px` each side)** and **3.6% bottom margin (`39px`)** plus `WrapStyle: 0` auto-wrap safety. Break each 12–22s spoken segment into **4–6 short timed cues** (~2.5–4.0s per cue). Prefer **1 crisp wide line (12–22 Traditional Chinese chars)** so every cue stays centered in the clean bottom band with generous breathing room—never stack 3+ lines, and never split compound nouns, person names, or numbers across lines (`台積電`, `黃仁勳`, `2,650 億美元`, `0050`).
   - **Selective Inline Emphasis**: Highlight 1–2 high-impact numbers or verdicts per cue using:
     - `**關鍵數字或核心結論**` -> luminous gold (`#FFD54F`)
     - `!!重挫、風險或警訊!!` -> vibrant coral-red (`#FF6B6B`)
   - **Fast Subtitle-Only Iteration**: `cli.py` excludes `subtitles` from per-clip video fingerprints, so editing `subtitles` reuses 100% of cached TTS WAVs and 100% of cached 1080p clips (re-burns ASS + exports SRT in ~20–30s with zero TTS cost!).

6. **Editorial Fact-Check, Independent Cross-Model Verification, Macroeconomics & Decisive Delivery (Mandatory)**:
   - **100% Verified Facts, Zero Fabrication**: Cross-check at least 2–3 credible sources via `search_web` before Stage 1. Explicitly tag verification status (`✅ 已證實新聞` / `⚠️ 市場傳聞` / `🧪 情境沙盤推演`). Never invent numbers or present hypothetical estimates as verified facts.
   - **Independent Cross-Check Audit Gate (#3 — Mandatory Before Stage 2)**: After drafting the script and data specs, ALWAYS launch an **independent adversarial Fact-Check Subagent** (separate `research` subagent context — using a different model when available — with fresh `search_web` verification) to audit every single number, date, earnings figure, upcoming catalyst date, and macroeconomic causal chain. Resolve every flagged error or weak claim before generating TTS/images.
   - **BLUF / Conclusion Up Front (#6 — First 30–45s)**: NEVER hide the main takeaway until minute 5. Within `0:15–0:45` right after the opening conflict hook, explicitly state the episode's **decisive core thesis** (`先講結論：...`) so impatient viewers get immediate high-value payoff and stay for the proof, macro logic, and catalyst calendar.
   - **Signature Channel Differentiator — 《總體經濟學小教室》 60-Second Plain-Language Macro Segment (#2)**:
     - **Plain-Language Terminology Rule (Mandatory)**: ALWAYS say and display the full term **「總體經濟學」** (e.g., `總體經濟學小教室`) — **NEVER** abbreviate it as `總經`, so general YouTube viewers immediately understand without finance-insider friction.
     - Unlike 99% of AI finance videos that merely summarize headlines, EVERY episode MUST feature a dedicated, recurring **60–75s signature teaching segment (`總體經濟學小教室｜看懂底層邏輯`)** that makes viewers bookmark and subscribe.
     - Execute it using the **3-Step Plain-Language Formula** (never dry academic jargon) on the channel's **dedicated vintage dark-green classroom chalkboard (`visual.type: "macro_chalkboard"`)** — visually distinct from cream-paper data slides so viewers immediately recognize「《總體經濟學小教室》時間到了！」:
       1. **Counter-Intuitive Hook (10s)**: Open with a crisp ritual cue (`暫停新聞 60 秒，進入總體經濟學小教室`) + a surprising everyday question that hooks attention (e.g., "為什麼經濟越熱、大家越怕央行升息？").
       2. **3–4 Step Chalkboard Causal Chain (25–30s via `macro_chalkboard` with `formula`, `steps`, and `takeaway`)**: Visually walk through the exact cause-and-effect chain on the dark-green oak-framed chalkboard (complete with chalk tray, colored chalks, blackboard eraser, dashed formula banner, and left-to-right `wiperight` chalk-write reveal). Pick whichever core principle best fits the day's news—**repeating core principles across episodes is completely welcome** so viewers internalize them (e.g., 利率與信用傳導鏈、美債殖利率與科技股本益比折現、台幣匯率與台積電出口毛利、庫存長鞭效應、資本支出折舊時間差、實質利率與風險資產定價).
       3. **🇹🇼 Taiwan Wallet Application (25–30s via `macro_chalkboard.takeaway` + symbolic illustration / `data_chart`)**: Immediately apply that exact formula back to the day's live news and translate it into tangible Taiwan personal stakes (0050 valuation, TSMC margins, NT$15M mortgage monthly interest, or Taiwan exports).
     - Double-check textbook accuracy via the independent fact-check subagent (e.g., rate-hike transmission: `利率升高 → 企業擴張與民間房貸／借貸變貴（信用緊縮） → 企業縮手、消費降溫 → 物價漲勢趨緩（通膨下降） → 招募凍結／失業率上升`, noting higher rates *increase* government interest burden rather than immediately cutting government borrowing).
   - **Mandatory Upcoming Catalyst Calendar (#4)**: Every episode MUST include a forward-looking `timeline` scene (**📅 接下來必盯大事行事曆**) listing verified known upcoming dates over the next 1–4 weeks (e.g., FOMC rate decision, CPI/PCE release, NVIDIA/TSMC/Big-Tech earnings, major AI model releases, ex-dividend/investor calls) and telling viewers exactly what to watch.
   - **Decisive Voice, Zero Spoken Disclaimer, Strong Comment CTA (#5)**:
     - Take a **clear, decisive editorial stance** on industry trends, financial structure, risk hierarchy, and historical benchmarks. NEVER hedge with wishy-washy phrasing (`有人看多也有人看空`, `你覺得呢？`).
     - **Compliance Red Line**: Be bold on macro/industry/risk logic, but NEVER give explicit buy/sell trade calls or price targets.
     - **No Spoken Disclaimer**: Keep the financial disclaimer strictly in the YouTube text description (`說明欄`) — never waste closing narration reciting it.
     - **Direct Closing CTA**: State your verdict clearly and explicitly prompt viewers: **`把你的想法打在留言區！`**
   - **Right Depth ("不能太膚淺，也不能太深入")**: Anchor arguments with verified numbers, translate jargon into plain Taiwanese Mandarin, avoid bloated adjectives (`史詩級`, `驚天動地`), and **do NOT add a looping corner animal VTuber** (preserve the clean *Economist* / *Johnny Harris* editorial aesthetic).

7. **Output Naming Convention (`<topic_slug>`) & Two-Stage Confirmation (Mandatory)**:
   - **Topic-Slug Naming (`<topic_slug>`)**: In all `--output <topic_slug>` commands and exported files (`output/<topic_slug>.mp4`, `output/<topic_slug>_script.json`, `output/<topic_slug>_thumbnail.jpg`, `output/<topic_slug>_youtube_upload.json`), `<topic_slug>` MUST be a **concise, descriptive snake_case topic identifier** (e.g., `tsmc_arizona_100b`, `fed_rate_cut_impact`, `2026-12-06_jensen_huang_nvidia_storm`), **NEVER** a bare timestamp (such as `20261208_223000`).
   - **Stage 1 (Standard OR Viral-Short Reverse-Upgrade Entry + Independent Fact-Audit)**:
     - *Standard entry*: Research & fact-check -> design BLUF 5-Act structure (including 1 macro principle + upcoming catalyst calendar + decisive verdict) -> run the **independent cross-check `research` subagent** to verify every fact, date, and macro chain -> present verified data, audit result, title options, full segment visual table (limiting new `image_ken_burns` illustrations to 5–8), and English prompts -> **STOP and wait for user approval**.
     - *Viral Short → Long-Form Upgrade Entry (`爆款 Short 反向升級成長片`)*: When the user supplies a strong-performing standalone Short script at `D:\Invest-Shorts-Generator\output\<short_bundle>_script.json`, directly read that Short's core thesis, verified facts, and key person/character setup as the Stage 1 seed, then expand it into a 5–8 minute 16:9 documentary by adding BLUF opening, full historical context, 1 verified macro principle, upcoming catalyst calendar, bull-vs-bear evidence, and programmatic dynamic data charts (`data_chart`, `timeline`, `causal_flow`, `scenario_matrix`), pass it through the independent fact-check subagent, and present Stage 1 for approval.
   - **Stage 2**: Only AFTER approval -> generate custom 16:9 illustrations (single-shot, move to workspace, delete external copies) -> write `content/<bundle>/metadata.json` with **1:1 verbatim `subtitles`** and `"thumbnail"` spec -> run `--preview-storyboard` and visually inspect `work/storyboard_<bundle>.png` -> execute `generate.py --content "content/<bundle>" --output "<topic_slug>"`.

---

## Cross-Repo Long-Form ↔ Shorts Synergy (`D:\Invest-Shorts-Generator`)

Designed to support a flexible **"2 Long-Form + 5 Shorts per week"** cadence between `D:\News-Video-Generator` (16:9 documentaries) and `D:\Invest-Shorts-Generator` (9:16 Shorts):

1. **Bidirectional Asset Archiving (Image Quota Saver)**:
   - `D:\Invest-Shorts-Generator` has `shared_assets_library_dir: "D:/News-Video-Generator/assets_library"` enabled.
   - After finishing each long-form episode, copy/archive **1–3 cleanest, highest-reuse** *The Economist / WSJ* gouache-and-oil hero illustrations into `assets_library/` (and reusable person portraits into `assets_library/people/`). Both repositories share assets bidirectionally to save Google AI Pro image quota and keep channel-wide visual branding consistent.

2. **Post-Long-Form Exit Handoff (`導流 Shorts 交接摘要` for `Invest-Shorts-Generator` Mode 4)**:
   - After every long-form episode finishes rendering and YouTube upload (producing `output/<topic_slug>_script.json` and `output/<topic_slug>_youtube_upload.json`), ALWAYS append a ready-to-paste **「導流 Shorts 交接摘要（直接貼給 `Invest-Shorts-Generator` Mode 4）」** block at the bottom of the final closing report using this exact structure:
     ```markdown
     ### 導流 Shorts 交接摘要（貼給 Invest-Shorts-Generator Mode 4）
     - 長片腳本路徑：`D:\News-Video-Generator\output\<topic_slug>_script.json`
     - 長片 YouTube `video_id`：`<video_id>`（未上傳則標註「待審片上傳」）
     - 建議拆出 2 支不爆雷導流 Shorts（留懸念導回長片）：
       1. **Angle A（同日上架｜衝突／人物／震撼數據鉤子）**：<切角核心衝突與懸念，點出關鍵數字但不說破最終結論>
       2. **Angle B（+2 天排程二次拉抬｜台灣荷包／供應鏈／投資盲點）**：<從 0050／台廠毛利／房市／匯率等台灣切身痛點切入，二次拉抬長片長尾流量>
     ```

---

## Cross-Machine Environment Setup Checklist

To reproduce identical visual quality and speed on any new computer:
1. **System Requirements**:
   - Python `>= 3.11`, `uv`, and `FFmpeg` (with `libass`, `xfade`, `zoompan`; optionally NVIDIA driver `>= 570.0` for `h264_nvenc`).
   - Traditional Chinese fonts installed on the OS:
     - Headings/Newspaper Serif: `NotoSerifTC-VF.ttf` (fallback: `msjhbd.ttc`)
     - Bold Sans & Burned ASS Subtitles: `msjhbd.ttc` / `Microsoft JhengHei` (fallback: `NotoSansTC-VF.ttf`)
2. **Configuration**:
   - Copy `example_config.yaml` to `config.yaml` and fill in `api.google_gemini_key_1..N` (7–9 keys recommended for reliable failover).
   - Keep `audio` at the `gemini-3.8-flash-tts` Voice Design `B2-A` defaults (`narration_tempo: 1.08`, `background_music_volume: 0.045`, `bgm_ducking_enabled: true`).
   - Optionally point `paths.shared_assets_library_dir` and `paths.shared_music_dir` to your Shorts repo or place reusable images in `assets_library/` and BGM in `music/music.mp3`.
3. **Commands**:
   ```powershell
   $env:UV_CACHE_DIR = "$PWD\.uv-cache"
   uv sync

   # 1. Pre-render 16:9 storyboard visual audit (ZERO TTS calls)
   uv run generate.py --content "content/<bundle>" --preview-storyboard

   # 2. Optional zero-API dry-run MP4 test
   uv run generate.py --content "content/<bundle>" --dry-run --output "<topic_slug>_dryrun"

   # 3. Full production render (TTS + 30fps clips + ducked BGM + libass 1:1 subtitles + 1280x720 thumbnail + YouTube chapters)
   uv run generate.py --content "content/<bundle>" --output "<topic_slug>"
   ```

---

## Episode Structures & Visual Scene Types Reference

### Format A (Primary): `#1 人物風暴深度拆解` (5.5–7 min, 22–26 segments)
- **Opening Hook + BLUF Verdict (0:00–0:45)**: Dramatic contrast illustration (`image_ken_burns`) + `newspaper_highlight` -> **state the decisive core thesis upfront** (`先講結論：...`) + channel slogan (`不跟風、不猜盤——從矽谷看懂影響你荷包的底層邏輯`).
- **Act 1 · 事件時間軸還原**: `chapter_card` -> `timeline` -> `image_ken_burns` / `data_chart` / `newspaper_highlight`.
- **Act 2 · 背後商業權力與底層總體經濟學邏輯**: `chapter_card` -> `newspaper_highlight` -> **`macro_chalkboard` (《總體經濟學小教室》專屬黑板教室)** -> `portrait_split` / `image_ken_burns`.
- **Act 3 · 產業基本面驗證**: `chapter_card` -> `portrait_split` -> `data_chart`.
- **Act 4 · 台灣視角三部曲**: `chapter_card` -> Stocks/Supply Chain, Livelihood/Rates/FX, Silicon Shield/Geopolitics.
- **Act 5 · 未來必盯大事行事曆與果決結論**: `chapter_card` -> **Upcoming Catalyst Calendar (`timeline`: verified known dates in next 1–4 weeks)** -> `scenario_matrix` -> closing `image_ken_burns` with decisive final verdict + direct comment CTA (`把你的想法打在留言區！`; disclaimer goes in YouTube description only, NOT spoken).

### Format B (Evergreen): `#3 「如果…」極端情境沙盤推演` (5.5–7 min, 20–24 segments)
- Clearly labeled `format: "what_if_scenario"` (`🧪 情境沙盤推演`), opens with BLUF thesis in the first 45s, walks through a chronological domino simulation (`Day 1–30` -> `Day 30–180` -> `Day 180–365`) anchored in verified data, 1 macro transmission chain (`causal_flow`), and historical crash benchmarks, and closes with a **Catalyst Calendar (`timeline`)**, 3-scenario `scenario_matrix`, decisive verdict, and direct `把你的想法打在留言區！` CTA (no spoken disclaimer).

### All 9 Built-In 16:9 Scene Types (Bottom 14.5% Reserved Clean for Subtitles)

| `visual.type` | Purpose | Transition / Motion | Quota Cost |
| :--- | :--- | :--- | :--- |
| `image_ken_burns` | Hero editorial art (5–8 max per episode) | 8K 4x sub-pixel smooth zoom | 1 Google AI Pro 16:9 image |
| `portrait_split` | 9:16 portrait matte left + quote/bullets right | 30fps `fade` bullet reveals | **0 quota** (reuses `assets_library/people/`) |
| `chapter_card` | 5-Act divider + soft chime + YouTube chapter | 30fps `wiperight` reveal | **0 quota** |
| `newspaper_highlight` | Press clipping + yellow highlighter sweep | 30fps `wiperight` highlight | **0 quota** |
| `timeline` | 2–5 chronological milestones | 30fps `wiperight` step reveals | **0 quota** |
| `data_chart` | Matplotlib `bar` / `line` / `area` (exact decimals) | 30fps `wipeup` / `wiperight` | **0 quota** |
| `causal_flow` | 3–4 step supply-chain / business impact chain (editorial paper) | 30fps `fade` step reveals | **0 quota** |
| `macro_chalkboard` | **《總體經濟學小教室》專屬深綠黑板教室** (`formula` + `steps` + `takeaway`, wooden frame + chalk tray/eraser) | 30fps `wiperight` chalk-write reveals | **0 quota** |
| `scenario_matrix` | 3-column What-If matrix (樂觀/基準/極端) | 30fps `fade` column reveals | **0 quota** |

---

## Stage 3 (Optional): High-CTR Cover Thumbnail & YouTube Upload (`upload_youtube.py`) — Mandatory Human Review Gate

- **LONG-FORM THUMBNAIL RULE (16:9 Long-Form ONLY — Shorts DO NOT need custom thumbnails)**:
  - Before presenting any finished 16:9 long-form video for upload review, ALWAYS include a `"thumbnail"` spec in `metadata.json` and generate a crisp **1280×720 (`< 2MB` JPEG)** high-CTR cover (`output/<topic_slug>_thumbnail.jpg`) via `generate.py` (or fast standalone `uv run generate.py --content "content/<bundle>" --output "<topic_slug>" --thumbnail-only`).
  - Zero extra image-generation quota: reuse the episode's best portrait (`layout: "portrait_drama"`) or dramatic 16:9 hero illustration (`layout: "hero_split"`).
  - Visually inspect the generated thumbnail JPEG via `read_file` before showing it to the user: verify ultra-large mobile-legible 2-line headline (`headline_top` + `headline_bottom`), high-contrast alert `badge`, punchy left-aligned `sub_pill`, `channel_tag` (`矽谷看台股`), zero fabricated numbers, and a clean bottom-right zone (so YouTube's duration pill never covers text).
- **HARD RULE — NEVER AUTO-UPLOAD**: After rendering any video or thumbnail, **NEVER** invoke `upload_youtube.py --confirm-upload` on your own. The user **MUST** review the finished video and thumbnail first (`審片＋審封面`).
- **Required Sequence When User Asks to Upload**:
  1. Craft **maximum-CTR, maximum-reach, 100%-factual** YouTube metadata (zero fabricated numbers!):
     - **Thumbnail**: 1280×720 `output/<topic_slug>_thumbnail.jpg` (auto-discovered by `upload_youtube.py`; only +50 free quota units).
     - **Title** (`<= 40` Chinese characters so mobile never truncates the hook): strong curiosity gap + real concrete number from the script + direct personal stake (`台積電` / `0050` / `台股` / `房價` / major ticker). Always offer 1 primary title + 1 alternative.
     - **Description**: first 2 lines packed with high-intent search keywords + official channel slogan (`不跟風、不猜盤——從矽谷看懂影響你荷包的底層邏輯。`) above the "Show more" fold -> 4 concise bullet takeaways -> exact verified `📌 章節時間軸` starting at `00:00` (from `output/<topic_slug>_chapters.txt`) -> direct comment CTA (`把你的想法打在留言區！`) -> **financial disclaimer (text description only, never spoken)** -> 5–7 focused `#hashtags`.
     - **Tags** (15–20 high-volume Taiwan + US finance keywords within YouTube's 480-char total budget).
  2. Present the clickable local `.mp4` link, the generated `_thumbnail.jpg` link, plus the full proposed title, description, tags, privacy setting, and quota estimate (`1,650 / 10,000` free daily units with thumbnail, zero AI tokens).
  3. Explicitly ask the user to review the video & thumbnail and confirm (`審片與封面確認後是否上傳？`).
  4. **ONLY after explicit user approval** for that specific video, run:
     ```powershell
     uv run upload_youtube.py --episode "<topic_slug>" --title "<approved_title>" --description-file "<desc_txt>" --tags "<comma_tags>" --privacy private --confirm-upload
     # Or attach a reviewed thumbnail to an already-uploaded video (+50 quota):
     uv run upload_youtube.py --video-id "<video_id>" --thumbnail "output/<topic_slug>_thumbnail.jpg" --confirm-upload
     ```
  5. Default to `--privacy private` (safe draft workflow & compatible with unverified Google Cloud OAuth apps) and least-privilege `youtube.upload` scope. Keep `youtube_client_secret.json` and `youtube_token.json` strictly local and gitignored.
  6. **Post-Upload Closing Step**: Immediately archive 1–3 reusable hero/portrait illustrations to `assets_library/` (or `assets_library/people/`) and include the **「導流 Shorts 交接摘要」** (with `output/<topic_slug>_script.json`, uploaded `video_id`, and Angle A / Angle B) at the bottom of the closing report so `D:\Invest-Shorts-Generator` (Mode 4) can produce the companion feeder Shorts.
