#!/usr/bin/env python3
"""
用途：將逐字稿 + 畫面描述，按時間軸合併成「事件流」
    格式：[MM:SS] 🗣 Speaker N: 說話內容
         [MM:SS] 📸 畫面: 操作描述
輸出：combined_timeline.txt
用法：python3 05_merge_timeline.py <video_name>
"""

import sys
import json
import os

def format_time(seconds: float) -> str:
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"{m:02d}:{s:02d}"

def merge(video_name: str):
    base_dir = "/Users/jim/Developer/videoSummary"
    tmp_dir = f"{base_dir}/tmp/{video_name}"
    transcript_path = f"{tmp_dir}/transcript.json"
    descriptions_path = f"{tmp_dir}/screen_descriptions.json"
    output_path = f"{tmp_dir}/combined_timeline.txt"

    # === 讀取逐字稿 ===
    speech_events = []
    if os.path.exists(transcript_path):
        with open(transcript_path, encoding="utf-8") as f:
            transcript = json.load(f)
        for seg in transcript.get("segments", []):
            start = seg.get("start", 0)
            text = seg.get("text", "").strip()
            speaker = seg.get("speaker", "Speaker")
            if text:
                speech_events.append({
                    "timestamp": start,
                    "type": "speech",
                    "speaker": speaker,
                    "content": text
                })
    else:
        print(f"⚠️  找不到逐字稿：{transcript_path}")

    # === 讀取截圖描述 ===
    screen_events = []
    if os.path.exists(descriptions_path):
        with open(descriptions_path, encoding="utf-8") as f:
            descriptions = json.load(f)
        for item in descriptions:
            ts = item.get("timestamp", 0)
            desc = item.get("description", "").strip()
            if desc and desc != "（畫面描述失敗）":
                screen_events.append({
                    "timestamp": ts,
                    "type": "screen",
                    "content": desc
                })
    else:
        print(f"⚠️  找不到截圖描述：{descriptions_path}")

    # === 合併並排序 ===
    all_events = speech_events + screen_events
    all_events.sort(key=lambda x: x["timestamp"])

    if not all_events:
        print("❌ 沒有任何事件可合併")
        sys.exit(1)

    # === 輸出事件流 ===
    lines = [
        f"# 事件流：{video_name}",
        f"# 語音片段：{len(speech_events)} 個",
        f"# 畫面截圖：{len(screen_events)} 張",
        "# " + "─" * 60,
        ""
    ]

    # 去除相鄰重複的畫面描述（相似度高的截圖只保留第一張）
    prev_screen = ""
    for event in all_events:
        ts = format_time(event["timestamp"])
        if event["type"] == "speech":
            speaker = event["speaker"]
            # 統一說話者標籤格式
            if "SPEAKER" in speaker.upper():
                num = speaker.replace("SPEAKER_", "").replace("SPEAKER", "")
                speaker = f"Speaker {num.strip()}"
            lines.append(f"[{ts}] 🗣 {speaker}：{event['content']}")
        elif event["type"] == "screen":
            content = event["content"]
            # 跳過與前一張過於相似的描述（超過 70% 相似）
            if prev_screen and len(set(content) & set(prev_screen)) / max(len(set(content)), 1) > 0.7:
                if abs(len(content) - len(prev_screen)) < 20:
                    continue
            lines.append(f"[{ts}] 📸 畫面：{content}")
            prev_screen = content

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"=== [05] 合併時間軸：{video_name} ===")
    print(f"✅ 事件流已儲存：{output_path}")
    print(f"   語音事件：{len(speech_events)} 個")
    print(f"   畫面事件：{len(screen_events)} 個")
    print(f"   合計事件：{len(all_events)} 個")

    # 預覽前 10 行
    print("\n--- 預覽（前 10 個事件）---")
    for line in lines[5:15]:
        print(line)
    if len(lines) > 15:
        print("...")

    return output_path

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法：python3 05_merge_timeline.py <video_name>")
        sys.exit(1)
    merge(sys.argv[1])
