#!/usr/bin/env python3
"""
batch_summary.py — 批次摘要寫作輔助工具

找出所有 pipeline_done 的影片，依序顯示 combined_timeline.txt，
提示 Claude Code 寫入摘要，驗證後更新狀態並清除暫存。

用法：
  python3 batch_summary.py           # 互動模式，逐一確認
  python3 batch_summary.py --list    # 只列出待摘要的影片，不執行
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

BASE_DIR    = os.environ.get("VIDEO_SUMMARY_DIR",
                             str(Path.home() / "Developer" / "videoSummary"))
STATUS_FILE = os.path.join(BASE_DIR, "batch_status.json")
TMP_DIR     = os.path.join(BASE_DIR, "tmp")
NOTIFY_SOUND = "/System/Library/Sounds/Submarine.aiff"
SUMMARY_MIN_CHARS = 500


def notify():
    subprocess.run(["afplay", NOTIFY_SOUND],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def atomic_save(data: dict):
    fd, tmp_path = tempfile.mkstemp(dir=BASE_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, STATUS_FILE)
    except Exception:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass
        raise


def load_status() -> dict | None:
    if not os.path.exists(STATUS_FILE):
        return None
    try:
        with open(STATUS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def get_timeline_path(video_name: str) -> str:
    return os.path.join(TMP_DIR, video_name, "combined_timeline.txt")


def get_summary_path(status: dict, video_name: str) -> str:
    video_dir = status.get("video_dir", "")
    return os.path.join(video_dir, f"{video_name}_summary.md")


def verify_summary(summary_path: str) -> bool:
    if not os.path.exists(summary_path):
        return False
    return os.path.getsize(summary_path) >= SUMMARY_MIN_CHARS


def cleanup_tmp(video_name: str):
    tmp_path = os.path.join(TMP_DIR, video_name)
    if os.path.exists(tmp_path):
        shutil.rmtree(tmp_path)
        print(f"  🗑️  已刪除暫存：{tmp_path}")


def mark_completed(status: dict, video_name: str):
    info = status["videos"].get(video_name)
    if not info:
        return
    info["status"] = "completed"
    info["completed_at"] = datetime.now().isoformat()
    # 更新統計
    s = status["stats"]
    s["pipeline_done"] = max(0, s["pipeline_done"] - 1)
    s["completed"] = s.get("completed", 0) + 1
    atomic_save(status)


def list_pending(status: dict) -> list[tuple[str, dict]]:
    """取得所有 pipeline_done 影片，依 started_at 排序"""
    pending = [
        (name, info)
        for name, info in status["videos"].items()
        if info["status"] == "pipeline_done"
    ]
    pending.sort(key=lambda x: x[1].get("started_at") or "")
    return pending


def print_separator(char="─", width=60):
    print(char * width)


def show_timeline(video_name: str, timeline_path: str):
    """顯示 combined_timeline.txt 內容"""
    print_separator("═")
    print(f"  影片：{video_name}")
    print_separator("─")
    if not os.path.exists(timeline_path):
        print("  ⚠️  找不到 combined_timeline.txt")
        return False
    with open(timeline_path, encoding="utf-8") as f:
        content = f.read()
    print(content)
    print_separator("─")
    return True


def process_video(status: dict, video_name: str, info: dict) -> bool:
    """處理單支影片的摘要流程，回傳是否成功"""
    timeline_path = get_timeline_path(video_name)
    summary_path  = get_summary_path(status, video_name)

    # 通知使用者（聲音）
    notify()

    # 顯示 timeline
    has_timeline = show_timeline(video_name, timeline_path)

    dur = ""
    if info.get("duration_seconds"):
        dur = f"（{info['duration_seconds']/60:.0f} 分鐘）"

    print()
    print(f"  📄 摘要輸出路徑：{summary_path}")
    if not has_timeline:
        print("  ⚠️  timeline 不存在，建議重新執行 batch_runner.py 補跑 Step 5")

    print()
    print("─" * 60)
    print("  請 Claude Code 依上方 timeline 寫入摘要，完成後按 Enter 確認。")
    print("  （輸入 s 跳過此影片，輸入 q 結束）")
    print("─" * 60)

    # 等待使用者輸入
    try:
        user_input = input("  > ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\n已中斷。")
        return False

    if user_input == "q":
        print("已退出。")
        sys.exit(0)
    if user_input == "s":
        print(f"  ⏭️  跳過：{video_name}")
        return False

    # 驗證摘要
    if verify_summary(summary_path):
        print(f"  ✅ 摘要已確認（{os.path.getsize(summary_path)} bytes）")
        mark_completed(status, video_name)
        cleanup_tmp(video_name)
        notify()
        return True
    else:
        print(f"  ⚠️  找不到或摘要太短：{summary_path}")
        print("  請確認 Claude Code 已將摘要寫入上方路徑後重試。")
        retry = input("  重新檢查？(y/N) ").strip().lower()
        if retry == "y":
            if verify_summary(summary_path):
                print(f"  ✅ 摘要確認成功")
                mark_completed(status, video_name)
                cleanup_tmp(video_name)
                notify()
                return True
            else:
                print("  ❌ 仍未找到有效摘要，跳過此影片。")
        return False


def main():
    ap = argparse.ArgumentParser(description="批次摘要寫作輔助")
    ap.add_argument("--list", action="store_true",
                    help="只列出待摘要影片，不執行互動流程")
    args = ap.parse_args()

    if not os.path.exists(STATUS_FILE):
        print(f"找不到狀態檔：{STATUS_FILE}")
        print("請先執行：python3 batch_runner.py --scan-only")
        sys.exit(1)

    status = load_status()
    if not status:
        print("無法讀取狀態檔。")
        sys.exit(1)

    pending = list_pending(status)

    if not pending:
        print("目前沒有待摘要的影片（pipeline_done 狀態）。")
        print("請先執行：python3 batch_runner.py --count N")
        sys.exit(0)

    print(f"共有 {len(pending)} 支影片等待摘要：")
    for i, (name, info) in enumerate(pending, 1):
        dur = f"{info['duration_seconds']/60:.0f}分" if info.get("duration_seconds") else "?"
        print(f"  {i:3d}. {name[:55]}  ({dur})")

    if args.list:
        sys.exit(0)

    print()
    print("═" * 60)
    print("  開始逐一處理摘要（Ctrl+C 可中斷，進度已自動儲存）")
    print("═" * 60)

    done = 0
    skipped = 0

    try:
        for video_name, info in pending:
            print()
            success = process_video(status, video_name, info)
            if success:
                done += 1
            else:
                skipped += 1
    except KeyboardInterrupt:
        print("\n\n已中斷。")

    print()
    print("═" * 60)
    print(f"  本次完成：{done} 支  |  跳過：{skipped} 支")
    print("═" * 60)

    if done > 0:
        notify()


if __name__ == "__main__":
    main()
