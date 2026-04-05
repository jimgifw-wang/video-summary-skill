# Video Summary Skill for Claude Code

將 OBS 錄製的技術會議 MKV 影片，自動處理成結構化知識摘要 Markdown。

## 功能

- **語音轉文字**：WhisperX（Whisper large-v3），支援中文 / 英文 / 自動偵測
- **場景截圖**：自動偵測畫面變化（閾值可調），不漏掉關鍵操作截圖
- **截圖描述**：Ollama Vision 模型描述每張截圖的操作內容
- **知識整合**：Claude Code 閱讀完整時間軸，生成結構化摘要

輸出格式（`*_summary.md`）：
- Context & Background
- 問題描述（含錯誤訊息原文）
- 嘗試過的方法（表格）
- 結論（解決方案 / Workaround / 未解決）
- Action Items
- 關鍵字標籤

---

## 安裝

### 需求

| 工具 | 版本 | 用途 |
|------|------|------|
| macOS / Linux | — | 作業系統 |
| Python | 3.10+ | WhisperX、截圖描述 |
| ffmpeg | 任意版本 | 音訊提取、截圖 |
| Ollama | 任意版本 | Vision 模型（截圖描述） |
| Claude Code | 最新版 | 生成最終摘要 |

### 一鍵安裝

```bash
# 1. Clone 此 repo
git clone https://github.com/jimgifw-wang/video-summary-skill.git
cd video-summary-skill

# 2. 執行安裝腳本（預設安裝至 ~/Developer/videoSummary）
bash install.sh

# 或指定自訂目錄
bash install.sh /your/custom/path
```

安裝腳本會自動：
1. 複製所有處理腳本到安裝目錄
2. 安裝 Claude Code skill 至 `~/.claude/commands/`
3. 確認並安裝 ffmpeg
4. 建立 Python venv 並安裝 WhisperX、PyTorch 等套件
5. 確認並設定 Ollama Vision 模型
6. 設定 `VIDEO_SUMMARY_DIR` 環境變數

### 手動安裝（進階）

```bash
# 1. 複製腳本
mkdir -p ~/Developer/videoSummary/scripts
cp scripts/* ~/Developer/videoSummary/scripts/
cp process_video.sh ~/Developer/videoSummary/
chmod +x ~/Developer/videoSummary/process_video.sh ~/Developer/videoSummary/scripts/*.sh

# 2. 安裝 Claude Code skill
mkdir -p ~/.claude/commands
cp skill/video-summary.md ~/.claude/commands/

# 3. 設定環境變數
echo 'export VIDEO_SUMMARY_DIR="$HOME/Developer/videoSummary"' >> ~/.zshrc

# 4. 建立 Python 環境
python3.13 -m venv ~/Developer/videoSummary/.venv
source ~/Developer/videoSummary/.venv/bin/activate
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install git+https://github.com/m-bain/whisperx.git
pip install requests Pillow

# 5. 下載 Ollama Vision 模型
ollama pull llama3.2-vision     # 完整版（~8GB，建議）
# 或
ollama pull moondream            # 輕量版（~1.7GB，品質較低）
```

---

## 使用方式

在 Claude Code 中執行：

```
/video-summary /path/to/your-recording.mkv
```

或直接用影片名稱（需在 `VIDEO_SUMMARY_DIR` 目錄下）：

```
/video-summary "2024-01-15 15-30-00"
```

Claude Code 會自動執行所有步驟，完成後在影片同目錄產生 `*_summary.md`。

### 只重新生成摘要（已有 transcript）

若已跑過 pipeline，只想重新生成摘要：

```
/video-summary /path/to/video.mkv
```

Skill 會偵測到中間檔案已存在，跳過耗時步驟，直接重新整合摘要。

---

## Pipeline 架構

```
MKV 影片
  │
  ├── [01] ffmpeg → audio.wav（16kHz mono WAV）
  │
  ├── [02] WhisperX → transcript.json
  │         - large-v3 模型（自動偵測語言）
  │         - Word-level 對齊時間戳
  │         - Speaker Diarization（需 HF_TOKEN）
  │
  ├── [03] ffmpeg scene detection → screenshots/*.jpg
  │         - 畫面變化 >10% 時截圖
  │         - 精確時間戳對照表
  │
  ├── [04] Ollama Vision → screen_descriptions.json
  │         - 每張截圖的操作內容描述
  │
  ├── [05] Python → combined_timeline.txt
  │         - 語音 + 截圖按時間軸合併
  │
  └── [06] Claude Code → *_summary.md  ← 最終輸出
```

暫存檔案位於 `$VIDEO_SUMMARY_DIR/tmp/{影片名稱}/`，處理完成後可刪除。

---

## 設定

### Speaker Diarization（多人對話）

```bash
export HF_TOKEN="hf_your_token_here"
```

取得方式：
1. 至 https://huggingface.co/pyannote/speaker-diarization-3.1 同意授權
2. 至 https://huggingface.co/settings/tokens 建立 Access Token

### 截圖靈敏度

修改 `scripts/03_screenshots.sh` 中的 `SCENE_THRESHOLD`：
- `0.05`：高靈敏度（每次小幅滾動都截圖，截圖數多）
- `0.1`：預設（適合 terminal / UI 操作錄影）
- `0.3`：低靈敏度（只截重大場景變化）

### Vision 模型

修改 `scripts/04_describe_screenshots.py` 中的 `VISION_MODEL`：
- `llama3.2-vision`：品質最佳，8GB
- `llava:7b`：均衡，4.7GB
- `moondream`：最輕量，1.7GB（對技術截圖辨識較弱）

---

## 常見問題

**Q：WhisperX 安裝失敗（numpy 版本衝突）**
確認使用 Python 3.10+，系統 Python 3.9 不支援。

**Q：Ollama 截圖描述品質差**
升級至更大的 Vision 模型（`ollama pull llava:7b` 或 `llama3.2-vision`），或在 Claude Code 中描述「截圖描述有誤，請以語音內容為主」。

**Q：第二步 WhisperX 很慢**
Apple Silicon 使用 CPU 模式，約 1:1 速度（8 分鐘影片需約 8 分鐘）。如需更快，改用 `mlx-whisper`（不支援 Speaker Diarization）。

**Q：如何批次處理多個影片**
```bash
for mkv in /path/to/recordings/*.mkv; do
  # 在 Claude Code 中逐一執行 /video-summary "$mkv"
  echo "待處理：$mkv"
done
```
