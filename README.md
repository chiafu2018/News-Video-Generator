# News Video Generator (16:9 Long-Form Financial Documentary)

為台灣與全球總經財經頻道打造的 **5–8 分鐘 16:9（1920×1080 @ 30fps）快節奏財經長片自動化製片管線**，採 **Agent + Python 混合架構（Python 僅呼叫 Gemini TTS API）**：

- **主打題材**：`#1 人物風暴深度拆解`（5 幕式 Johnny Harris / Economist 紀錄片結構）與 `#3 「如果…」極端情境沙盤推演`
- **真人感台灣男聲 (`gemini-3.8-flash-tts` Voice Design `B2-A`) ＋ 1.08x 無變調俐落語速**：告別舊版 AI 播報腔與金屬感，單集鎖定同一組原創台灣聲線、以 FFmpeg `atempo=1.08` 保持明快節奏；背景音樂降至 `0.045` 並內建 **Sidechain 自動壓低（Ducking）**，確保人聲 100% 清晰突出
- **1:1 逐字精準字幕**：長片字幕與口播台詞 1:1 對應（支援 `**金色重點**`、`!!紅字警示!!` 雙色標記，內建 `WrapStyle: 0` 自動防裁切，同步匯出乾淨 YouTube `.srt`）
- **絲滑 30fps 無抖動畫質**：主圖採 8K（4× 超取樣）平滑無微震 Ken Burns；圖表／剪報／時間軸／因果鏈／情境矩陣全面採原生 FFmpeg 30fps `xfade` 動態轉場
- **零本機 GPU 生圖**：絕不使用本機 GPU 跑 AI 生圖或 2.5D 深度視差；僅用於 FFmpeg 硬體編碼（`h264_nvenc`，驅動 `< 570` 或無 GPU 機器會自動無痛切換高速多執行緒 `libx264`）
- **跨機可重現與本地化快取**：所有製片規範完整固化於 `.agents/skills/long-form-finance-video/SKILL.md`，程式啟動自動將 `TEMP` / `TMP` / `MPLCONFIGDIR` 導向專案內 `work/.tmp`，換電腦拉下專案即可 100% 重現同等品質
- **無痛複用短片資產**：透過 `portrait_split` 分屏人物卡，可直接把共享圖庫的 9:16 人物插畫融入 16:9 橫片（零裁切、零額度消耗）

## 內建 8 種 16:9 紀錄片視覺引擎

1. `image_ken_burns`：Google AI Pro 16:9 手繪主圖（全片僅需 5–8 張）＋ 8K 超取樣平滑無抖動縮放 ＋ 右上數據卡
2. `portrait_split`：人物焦點分屏卡（左側原比例放 9:16 人物畫作，右側放引語與重點條列）
3. `chapter_card`：5 幕章節過場卡（附原生 30fps 進度條、柔和提示音與 YouTube 章節時間軸匯出）
4. `newspaper_highlight`：報紙新聞剪報 ＋ 原生 30fps 黃色螢光筆劃重點（Vox / Johnny Harris 風格）
5. `timeline`：事件關鍵時間軸還原動畫（原生 30fps 滑動轉場）
6. `data_chart`：Matplotlib 動態折線圖／長條圖／面積圖（精確雙位小數、100% 繁體中文零亂碼）
7. `causal_flow`：商業與供應鏈傳導鏈流程圖
8. `scenario_matrix`：「如果…」樂觀／基準／極端三劇本沙盤推演矩陣

## 快速開始

### 1. 設定 `config.yaml`（可直接沿用短片專案的 7 把 Gemini Key）
```powershell
Copy-Item example_config.yaml config.yaml
# 接著把 D:\Invest-Shorts-Generator\config.yaml 裡的 google_gemini_key_1..7 填進 config.yaml
```

### 2. 安裝相依套件（快取鎖定在 D 槽）
```powershell
$env:UV_CACHE_DIR = "D:\News-Video-Generator\.uv-cache"
uv sync
```

### 3. 零 TTS 額度預覽 16:9 分鏡表（Storyboard）
```powershell
uv run generate.py --content "content/demo_tsmc_storm" --preview-storyboard
# 檢視 work/storyboard_demo_tsmc_storm.png
```

### 4. 零 TTS 額度端到端出片測試（Dry-Run）
```powershell
uv run generate.py --content "content/demo_tsmc_storm" --dry-run --output demo_preview
```

### 5. 正式配音＋出片
```powershell
uv run generate.py --content "content/<your_bundle>" --output "<episode_name>"
```
輸出檔案全部位於 `output/`：
- `<episode_name>.mp4`（1080p 16:9 完整長片，內建 `libass` 精準雙色重點字幕）
- `<episode_name>_thumbnail.jpg`（1280×720 高點擊率 YouTube 長片專屬封面，自動避開右下角片長區）
- `<episode_name>.srt`（乾淨 YouTube CC 字幕檔）
- `<episode_name>_chapters.txt`（可直接貼進 YouTube 說明欄的章節時間軸）
- `<episode_name>_script.json`（標準化腳本備份）

若只需單獨微調重產長片封面（零 TTS 額度、1 秒完成）：
```powershell
uv run generate.py --content "content/<your_bundle>" --output "<episode_name>" --thumbnail-only
```

> **關於 RTX 3070 `h264_nvenc` 硬體加速**：管線啟動時會自動偵測 `h264_nvenc`。若你的 NVIDIA 驅動低於 `570.0`（NVENC API 12.1 vs FFmpeg 13.0），管線會自動切換至高速多執行緒 `libx264`；只要日後更新 NVIDIA 驅動至 570 以上，就會自動無痛啟用 3070 硬體編碼。

### 6. 上傳至 YouTube（官方 YouTube Data API v3・免費且內建審片確認閘門）

1. 到 [Google Cloud Console](https://console.cloud.google.com/) 啟用 **YouTube Data API v3** → 設定 OAuth 同意畫面（External + 加入你的頻道 Gmail 到 Test users）→ 建立 **電腦版應用程式 (Desktop app)** OAuth 用戶端 ID → 下載 JSON 存成 `youtube_client_secret.json`（已列入 `.gitignore`）。
2. 首次授權登入（只需做一次，不消耗 AI Token）：
   ```powershell
   uv run upload_youtube.py --auth-only
   ```
3. 先檢視審片預覽（預設不會上傳）：
   ```powershell
   uv run upload_youtube.py --episode "<episode_name>" --dry-run
   ```
4. **審片確認無誤後**，加上 `--confirm-upload` 正式上傳（預設設為 `private` 草稿，自動帶入標題、章節時間軸說明欄、標籤與 `.srt` CC 字幕）：
   ```powershell
   uv run upload_youtube.py --episode "<episode_name>" --privacy private --confirm-upload
   ```
