#!/bin/bash
# 用途：從影片截圖，使用場景變化偵測（畫面差異超過閾值時截圖）
# 用法：bash 03_screenshots.sh "影片路徑"

VIDEO_PATH="$1"
VIDEO_NAME=$(basename "$VIDEO_PATH" .mkv)
TMP_DIR="/Users/jim/Developer/videoSummary/tmp/${VIDEO_NAME}"
SCREENSHOTS_DIR="${TMP_DIR}/screenshots"
SHOWINFO_LOG="${TMP_DIR}/showinfo.log"

# 場景變化閾值（0.0-1.0，越小越靈敏）
# 0.1 = 畫面有 10% 變化就截圖（適合 terminal/UI 操作錄影）
SCENE_THRESHOLD="0.1"

mkdir -p "${SCREENSHOTS_DIR}"
rm -f "${SCREENSHOTS_DIR}"/*.jpg  # 清除舊截圖

echo "=== [03] 影片截圖（場景變化偵測，閾值=${SCENE_THRESHOLD}）：${VIDEO_NAME} ==="
echo "影片：${VIDEO_PATH}"

# 場景變化偵測截圖
# select='gt(scene,N)': 畫面與前一幀差異超過 N 時截圖
# showinfo: 將每幀時間戳寫入 stderr（用於建立時間戳對照表）
ffmpeg -i "${VIDEO_PATH}" \
  -vf "select='gt(scene\,${SCENE_THRESHOLD})',showinfo" \
  -vsync vfr \
  "${SCREENSHOTS_DIR}/%05d.jpg" \
  -y 2>"${SHOWINFO_LOG}"

COUNT=$(ls -1 "${SCREENSHOTS_DIR}"/*.jpg 2>/dev/null | wc -l | tr -d ' ')
echo "   場景偵測截圖數：${COUNT} 張"

# Fallback：場景偵測截圖太少時，補加固定間隔截圖
if [ "${COUNT}" -lt "3" ]; then
  echo "⚠️  場景偵測截圖過少，改用固定間隔（每 30 秒）..."
  rm -f "${SCREENSHOTS_DIR}"/*.jpg
  ffmpeg -i "${VIDEO_PATH}" \
    -vf "fps=1/30" \
    "${SCREENSHOTS_DIR}/%05d.jpg" \
    -y 2>/dev/null
fi

# 從 showinfo log 解析時間戳，建立截圖檔名→時間戳對照表
python3 - "${SCREENSHOTS_DIR}" "${SHOWINFO_LOG}" "${TMP_DIR}/screenshot_timestamps.txt" << 'PYEOF'
import sys, os, glob, re

screenshots_dir = sys.argv[1]
showinfo_log = sys.argv[2]
output_file = sys.argv[3]

screenshots = sorted(glob.glob(f"{screenshots_dir}/*.jpg"))

# 從 showinfo 解析 pts_time（showinfo 輸出在 stderr，格式如下）
# [Parsed_showinfo_1 @ 0x...] n:0 pts:900 pts_time:30.000 ...
timestamps = []
if os.path.exists(showinfo_log):
    with open(showinfo_log, errors="replace") as f:
        for line in f:
            m = re.search(r'pts_time:([\d.]+)', line)
            if m:
                timestamps.append(float(m.group(1)))

with open(output_file, "w") as f:
    for i, path in enumerate(screenshots):
        basename = os.path.basename(path)
        ts = timestamps[i] if i < len(timestamps) else i * 30
        f.write(f"{basename}\t{ts}\n")

print(f"截圖完成：{len(screenshots)} 張，時間戳解析：{len(timestamps)} 個")
PYEOF

echo "✅ 截圖完成：${SCREENSHOTS_DIR}"
ls -1 "${SCREENSHOTS_DIR}" | wc -l | xargs echo "   最終截圖數量："
