---
description: 將 MKV 影片（OBS 錄製的技術會議）自動處理成結構化知識摘要 Markdown。執行完整 pipeline：提取音訊 → Whisper 轉文字 → 場景截圖 → Vision 描述 → 合併時間軸 → Claude Code 生成摘要。
---

使用者想要對 MKV 影片產生知識摘要。影片路徑（或影片名稱）為：$ARGUMENTS

請按照以下步驟執行：

## 前置確認

1. 設定基礎目錄變數：
   - `BASE_DIR`：讀取環境變數 `VIDEO_SUMMARY_DIR`，若未設定則預設為 `$HOME/Developer/videoSummary`
   - `SCRIPTS_DIR`：`$BASE_DIR/scripts`
   - `VENV`：`$BASE_DIR/.venv/bin/activate`

2. 判斷輸入是完整路徑還是影片名稱：
   - 若 `$ARGUMENTS` 以 `.mkv` 結尾且包含 `/`，視為完整路徑
   - 否則，視為影片名稱，在 `$BASE_DIR` 下尋找對應的 `.mkv` 檔

3. 確認影片檔案存在，取得：
   - `VIDEO_PATH`：影片完整路徑
   - `VIDEO_NAME`：不含 `.mkv` 的檔案名
   - `VIDEO_DIR`：影片所在目錄
   - `TMP_DIR`：`$BASE_DIR/tmp/$VIDEO_NAME`

## 執行 Pipeline

對每個步驟，先檢查輸出檔是否已存在（避免重複執行耗時步驟）。

### Step 1：提取音訊
- 檢查：`$TMP_DIR/audio.wav` 是否存在
- 若不存在：執行 `bash "$SCRIPTS_DIR/01_extract_audio.sh" "$VIDEO_PATH"`

### Step 2：語音轉文字（WhisperX）
- 檢查：`$TMP_DIR/transcript.json` 是否存在
- 若不存在：執行 `source $VENV && python3 "$SCRIPTS_DIR/02_transcribe.py" "$VIDEO_NAME"`
- 注意：首次執行會下載 Whisper large-v3 模型（~3GB），需要等待

### Step 3：場景截圖
- 檢查：`$TMP_DIR/screenshots/` 目錄是否有 `.jpg` 檔
- 若不存在：執行 `bash "$SCRIPTS_DIR/03_screenshots.sh" "$VIDEO_PATH"`

### Step 4：截圖描述（Ollama Vision）
- 檢查：`$TMP_DIR/screen_descriptions.json` 是否存在
- 若不存在：執行 `source $VENV && python3 "$SCRIPTS_DIR/04_describe_screenshots.py" "$VIDEO_NAME"`
- 若 Ollama 未啟動，提示使用者執行 `ollama serve`

### Step 5：合併時間軸
- 執行：`source $VENV && python3 "$SCRIPTS_DIR/05_merge_timeline.py" "$VIDEO_NAME"`
- （每次都重新執行，確保使用最新的截圖描述）

### Step 6：Claude Code 生成知識摘要（你的核心任務）

執行 `source $VENV && python3 "$SCRIPTS_DIR/06_generate_summary.py" "$VIDEO_NAME" "$VIDEO_DIR"` 以建立模板。

然後**仔細閱讀** `$TMP_DIR/combined_timeline.txt` 的完整內容。

根據時間軸，用**繁體中文**填寫以下格式的知識摘要，寫入 `$VIDEO_DIR/${VIDEO_NAME}_summary.md`：

```markdown
# {VIDEO_NAME}

> **摘要生成日期**：{今天日期}
> **來源影片**：{VIDEO_NAME}.mkv
> **參與者**：{從內容判斷}

---

## 📋 Context & Background
（背景：什麼環境、什麼工作流程、哪些人參與。2-4 句，不要流水帳）

---

## 🔴 問題描述
（清楚說明遇到什麼問題，包含重要錯誤訊息的原文引用）

---

## 🔄 嘗試過的方法

| 時間 | 方法 | 結果 |
|------|------|------|
| [MM:SS] | ... | ✅/❌/🔄 |

---

## ✅ 結論

### 解決方案 / ⚠️ Workaround / ❌ 尚未解決
（視情況填寫其中一個或多個，解決方案要讓人能重現）

---

## 📌 Action Items / Follow-up

- [ ] ...

---

## 🔑 關鍵字 / 搜尋標籤

`tag1` `tag2` `tag3`

---

## 📎 相關資源

（連結、文件、issue 等）
```

**摘要撰寫原則**：
- 要有知識整合的觀點，不要只是流水帳
- 關鍵錯誤訊息、指令、版本號要完整引用
- 截圖描述若出現明顯錯誤（如 moondream 誤識），以語音內容為準
- 如果問題解決了，結論要讓未來的人能依此重現解法

完成後告知使用者摘要已寫入的路徑。
