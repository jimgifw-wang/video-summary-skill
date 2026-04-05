#!/usr/bin/env python3
"""
用途：使用 Ollama Vision 模型描述每張截圖的畫面內容
    - 識別 terminal 指令、錯誤訊息、UI 操作、程式碼等
    - 輸出帶時間戳的 JSON 格式
用法：python3 04_describe_screenshots.py <video_name>
"""

import sys
import json
import os
import glob
import base64
import requests
import time

OLLAMA_URL = "http://localhost:11434/api/generate"
VISION_MODEL = "moondream"

SYSTEM_PROMPT = """你是一個專業的技術螢幕截圖分析師。
分析這張截圖，用繁體中文簡潔描述畫面上的操作內容。
重點描述：
- Terminal/命令列中執行的指令和輸出
- 錯誤訊息或警告訊息（完整引用重要的錯誤文字）
- 開啟的應用程式或視窗
- 程式碼的關鍵變更
- 瀏覽器中的網頁內容（如有）
- 任何重要的設定變更

格式：一到三句話的簡潔描述。不要說「這張截圖顯示...」，直接描述看到的內容。"""

def encode_image(image_path: str) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def describe_image(image_path: str, retry: int = 3) -> str:
    image_data = encode_image(image_path)
    payload = {
        "model": VISION_MODEL,
        "prompt": "描述這張截圖的操作內容：",
        "system": SYSTEM_PROMPT,
        "images": [image_data],
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_predict": 200
        }
    }
    for attempt in range(retry):
        try:
            response = requests.post(OLLAMA_URL, json=payload, timeout=60)
            response.raise_for_status()
            return response.json().get("response", "（無法描述）").strip()
        except Exception as e:
            if attempt < retry - 1:
                print(f"   重試 {attempt + 1}/{retry}：{e}")
                time.sleep(2)
            else:
                print(f"   ❌ 描述失敗：{e}")
                return "（畫面描述失敗）"

def check_ollama():
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=5)
        models = [m["name"] for m in r.json().get("models", [])]
        if not any(VISION_MODEL in m for m in models):
            print(f"⚠️  找不到 {VISION_MODEL} 模型，嘗試拉取...")
            os.system(f"ollama pull {VISION_MODEL}")
        return True
    except Exception:
        print("❌ Ollama 服務未啟動，請執行：ollama serve")
        return False

def process(video_name: str):
    base_dir = "/Users/jim/Developer/videoSummary"
    tmp_dir = f"{base_dir}/tmp/{video_name}"
    screenshots_dir = f"{tmp_dir}/screenshots"
    timestamps_file = f"{tmp_dir}/screenshot_timestamps.txt"
    output_path = f"{tmp_dir}/screen_descriptions.json"

    if not check_ollama():
        sys.exit(1)

    # 讀取時間戳對照表
    timestamps = {}
    if os.path.exists(timestamps_file):
        with open(timestamps_file) as f:
            for line in f:
                parts = line.strip().split("\t")
                if len(parts) == 2:
                    filename, ts = parts
                    timestamps[filename] = float(ts)

    screenshots = sorted(glob.glob(f"{screenshots_dir}/*.jpg"))
    print(f"=== [04] 截圖描述：{video_name} ===")
    print(f"共 {len(screenshots)} 張截圖需要描述")

    descriptions = []
    for i, path in enumerate(screenshots):
        filename = os.path.basename(path)
        timestamp = timestamps.get(filename, i * 30)

        print(f"  [{i+1}/{len(screenshots)}] t={timestamp:.0f}s：{filename}")
        desc = describe_image(path)
        print(f"    → {desc[:80]}...")

        descriptions.append({
            "filename": filename,
            "timestamp": timestamp,
            "timestamp_formatted": f"{int(timestamp//60):02d}:{int(timestamp%60):02d}",
            "description": desc
        })

        # 每 10 張存一次（防止意外中斷）
        if (i + 1) % 10 == 0:
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(descriptions, f, ensure_ascii=False, indent=2)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(descriptions, f, ensure_ascii=False, indent=2)

    print(f"✅ 截圖描述完成：{output_path}")
    return output_path

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法：python3 04_describe_screenshots.py <video_name>")
        sys.exit(1)
    process(sys.argv[1])
