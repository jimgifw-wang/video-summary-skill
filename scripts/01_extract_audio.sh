#!/bin/bash
# 用途：從 MKV 提取音訊，轉成 WAV（Whisper 最佳格式）
# 用法：bash 01_extract_audio.sh "影片路徑"

VIDEO_PATH="$1"
VIDEO_NAME=$(basename "$VIDEO_PATH" .mkv)
TMP_DIR="/Users/jim/Developer/videoSummary/tmp/${VIDEO_NAME}"

mkdir -p "${TMP_DIR}"

echo "=== [01] 提取音訊：${VIDEO_NAME} ==="

ffmpeg -i "${VIDEO_PATH}" \
  -vn \
  -acodec pcm_s16le \
  -ar 16000 \
  -ac 1 \
  "${TMP_DIR}/audio.wav" \
  -y 2>&1

if [ $? -eq 0 ]; then
  echo "✅ 音訊提取完成：${TMP_DIR}/audio.wav"
else
  echo "❌ 音訊提取失敗"
  exit 1
fi
