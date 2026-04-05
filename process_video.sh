#!/bin/bash
# ===================================================================
# process_video.sh — 影片知識摘要主流程
# 用法：bash process_video.sh "影片路徑"
# 範例：bash process_video.sh "/Users/jim/Developer/videoSummary/2023-02-01 12-12-05.mkv"
# ===================================================================

set -e  # 任何步驟失敗即停止

VIDEO_PATH="$1"

if [ -z "${VIDEO_PATH}" ]; then
  echo "用法：bash process_video.sh <影片路徑>"
  exit 1
fi

if [ ! -f "${VIDEO_PATH}" ]; then
  echo "❌ 找不到影片：${VIDEO_PATH}"
  exit 1
fi

# 設定變數
VIDEO_DIR=$(dirname "${VIDEO_PATH}")
VIDEO_NAME=$(basename "${VIDEO_PATH}" .mkv)
BASE_DIR="/Users/jim/Developer/videoSummary"
SCRIPTS_DIR="${BASE_DIR}/scripts"

# 啟動虛擬環境
source "${BASE_DIR}/.venv/bin/activate"

echo ""
echo "╔══════════════════════════════════════════════════╗"
echo "║      Video Knowledge Summary Pipeline           ║"
echo "╠══════════════════════════════════════════════════╣"
echo "║  影片：${VIDEO_NAME}"
echo "║  目錄：${VIDEO_DIR}"
echo "╚══════════════════════════════════════════════════╝"
echo ""

# Step 1：提取音訊
bash "${SCRIPTS_DIR}/01_extract_audio.sh" "${VIDEO_PATH}"

# Step 2：語音轉文字
python3 "${SCRIPTS_DIR}/02_transcribe.py" "${VIDEO_NAME}"

# Step 3：截圖
bash "${SCRIPTS_DIR}/03_screenshots.sh" "${VIDEO_PATH}"

# Step 4：截圖描述
python3 "${SCRIPTS_DIR}/04_describe_screenshots.py" "${VIDEO_NAME}"

# Step 5：合併時間軸
python3 "${SCRIPTS_DIR}/05_merge_timeline.py" "${VIDEO_NAME}"

# Step 6：生成摘要（由 Claude Code 完成）
python3 "${SCRIPTS_DIR}/06_generate_summary.py" "${VIDEO_NAME}" "${VIDEO_DIR}"

echo ""
echo "════════════════════════════════════════════════════"
echo "✅ Pipeline 完成！"
echo "   事件流：${BASE_DIR}/tmp/${VIDEO_NAME}/combined_timeline.txt"
echo "   摘要：${VIDEO_DIR}/${VIDEO_NAME}_summary.md"
echo ""
echo "📌 最後步驟：Claude Code 請讀取事件流，填寫 summary.md"
echo "════════════════════════════════════════════════════"
