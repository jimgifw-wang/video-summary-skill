#!/usr/bin/env python3
"""
batch_runner.py — 批次影片摘要 Pipeline 控制器（Step 1-6）

用法：
  python3 batch_runner.py [--dir DIR] [--count N] [--hours H] [--minutes M] [--scan-only]

暫停：Ctrl+C 一次（等目前 step 完成後停止）
強停：Ctrl+C 兩次（立即中止）
繼續：重新執行同樣指令，自動從中斷處接續

Step 6（摘要撰寫）由 Claude Code 完成：
  Steps 1-5 完成後，程式印出 timeline 並等待 Claude Code 寫入 summary.md，
  偵測到檔案後自動繼續下一支。
"""

import argparse
import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

# ── 設定 ──────────────────────────────────────────────────────────────────
BASE_DIR = os.environ.get("VIDEO_SUMMARY_DIR",
                          str(Path.home() / "Developer" / "videoSummary"))
SCRIPTS_DIR   = os.path.join(BASE_DIR, "scripts")
VENV_PYTHON   = os.path.join(BASE_DIR, ".venv", "bin", "python3")
STATUS_FILE   = os.path.join(BASE_DIR, "batch_status.json")
DEFAULT_DIR   = "/Volumes/SP PHD U3/01_Work/Microsoft/Training_Videos/工作影片"
SKIP_PATTERNS = ["jimPhotosLibrary.photoslibrary"]
VIDEO_EXTS    = {".mkv", ".mp4", ".webm", ".avi", ".mov", ".m4v"}
NOTIFY_SOUND  = "/System/Library/Sounds/Submarine.aiff"

STEP_NAMES = {
    "audio":        "ffmpeg 音訊提取",
    "transcript":   "WhisperX 語音轉文字",
    "screenshots":  "ffmpeg 場景截圖",
    "descriptions": "Ollama 截圖描述",
    "timeline":     "合併時間軸",
    "summary":      "Claude Code 生成知識摘要",
}

SUMMARY_POLL_INTERVAL = 10    # 秒：偵測 summary.md 的輪詢間隔
SUMMARY_TIMEOUT       = 3600  # 秒：Step 6 最長等待時間（60 分鐘）

# ── Ctrl+C 處理 ────────────────────────────────────────────────────────────
_interrupted  = False
_force_quit   = False
_current_proc = None


def _sigint_handler(sig, frame):
    global _interrupted, _force_quit
    if _interrupted:
        _force_quit = True
        print("\n\n[!!] 強制中斷，終止目前程序...")
        if _current_proc and _current_proc.poll() is None:
            _current_proc.terminate()
    else:
        _interrupted = True
        print("\n\n[Ctrl+C] 收到中斷請求，等待目前步驟完成後停止...")
        print("         再按一次 Ctrl+C 強制立即停止。")


signal.signal(signal.SIGINT, _sigint_handler)


# ── 工具 ───────────────────────────────────────────────────────────────────
def notify():
    try:
        subprocess.run(["afplay", NOTIFY_SOUND], capture_output=True, timeout=5)
    except Exception:
        pass


def atomic_save(data: dict, path: str):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_status() -> dict:
    if os.path.exists(STATUS_FILE):
        try:
            with open(STATUS_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "video_dir": DEFAULT_DIR,
        "last_scan": None,
        "stats": {"total": 0, "completed": 0, "pipeline_done": 0,
                  "in_progress": 0, "pending": 0, "errors": 0},
        "current": None,
        "avg_seconds_per_video": None,
        "videos": {}
    }


def recount(status: dict):
    c = {"completed": 0, "pipeline_done": 0,
         "in_progress": 0, "pending": 0, "errors": 0}
    for v in status["videos"].values():
        s = v["status"]
        if s == "writing_summary":
            c["pipeline_done"] += 1   # 歸類到同一欄位顯示
        elif s in c:
            c[s] += 1
    status["stats"].update(c)
    status["stats"]["total"] = len(status["videos"])


def get_duration(path: str) -> float | None:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=30
        )
        v = r.stdout.strip()
        return float(v) if v else None
    except Exception:
        return None


# ── 完成判斷 ───────────────────────────────────────────────────────────────
def step_done(step: str, name: str) -> bool:
    base = os.path.join(BASE_DIR, "tmp", name)
    match step:
        case "audio":
            return os.path.exists(os.path.join(base, "audio.wav"))
        case "transcript":
            return os.path.exists(os.path.join(base, "transcript.json"))
        case "screenshots":
            return len(glob.glob(os.path.join(base, "screenshots", "*.jpg"))) > 0
        case "descriptions":
            return os.path.exists(os.path.join(base, "screen_descriptions.json"))
        case "timeline":
            return os.path.exists(os.path.join(base, "combined_timeline.txt"))
    return False


def summary_done(name: str, video_path: str) -> bool:
    p = Path(video_path).parent / f"{name}_summary.md"
    return p.exists() and p.stat().st_size > 500


def ollama_ok() -> bool:
    try:
        import urllib.request
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3)
        return True
    except Exception:
        return False


# ── Subprocess 執行 ────────────────────────────────────────────────────────
def run_proc(cmd: list, name: str, step_key: str, env=None) -> bool:
    global _current_proc
    log_dir = os.path.join(BASE_DIR, "tmp", name)
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, f"step_{step_key}.log")

    with open(log_path, "w", encoding="utf-8") as log_fh:
        try:
            proc = subprocess.Popen(
                cmd, stdout=log_fh, stderr=subprocess.STDOUT,
                env=env or os.environ.copy()
            )
            _current_proc = proc
            while proc.poll() is None:
                if _force_quit:
                    proc.terminate()
                    proc.wait()
                    _current_proc = None
                    return False
                time.sleep(1)
            _current_proc = None
            return proc.returncode == 0
        except Exception as e:
            with open(log_path, "a") as f:
                f.write(f"\n[EXCEPTION] {e}\n")
            _current_proc = None
            return False


def venv_env() -> dict:
    env = os.environ.copy()
    env["PATH"] = os.path.join(BASE_DIR, ".venv", "bin") + ":" + env.get("PATH", "")
    env["VIRTUAL_ENV"] = os.path.join(BASE_DIR, ".venv")
    return env


def run_step(step: str, name: str, video_path: str) -> bool:
    env = venv_env()
    is_mkv = Path(video_path).suffix.lower() == ".mkv"
    tmp_dir = os.path.join(BASE_DIR, "tmp", name)
    os.makedirs(tmp_dir, exist_ok=True)

    if step == "audio":
        if is_mkv:
            cmd = ["bash", os.path.join(SCRIPTS_DIR, "01_extract_audio.sh"), video_path]
        else:
            # 直接呼叫 ffmpeg（.mkv 以外格式）
            cmd = ["ffmpeg", "-i", video_path, "-vn",
                   "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
                   os.path.join(tmp_dir, "audio.wav"), "-y"]

    elif step == "transcript":
        cmd = [VENV_PYTHON, os.path.join(SCRIPTS_DIR, "02_transcribe.py"), name]

    elif step == "screenshots":
        if is_mkv:
            cmd = ["bash", os.path.join(SCRIPTS_DIR, "03_screenshots.sh"), video_path]
        else:
            # 直接呼叫 ffmpeg（.mkv 以外格式）
            ss_dir = os.path.join(tmp_dir, "screenshots")
            os.makedirs(ss_dir, exist_ok=True)
            showinfo = os.path.join(tmp_dir, "showinfo.log")
            ffmpeg_cmd = (
                f'ffmpeg -i "{video_path}" '
                f'-vf "select=\'gt(scene\\,0.1)\',showinfo" -vsync vfr '
                f'"{ss_dir}/%05d.jpg" -y 2>"{showinfo}"'
            )
            ts_cmd = (
                f'python3 -c "'
                f'import os,glob,re\n'
                f'ss=sorted(glob.glob(\\"{ss_dir}/*.jpg\\"))\n'
                f'ts=[float(m.group(1)) for line in open(\\"{showinfo}\\",errors=\\"replace\\") '
                f'for m in [re.search(r\\"pts_time:([\\\\d.]+)\\",line)] if m]\n'
                f'open(\\"{tmp_dir}/screenshot_timestamps.txt\\",\\"w\\")'
                f'.write(\\"\\\\n\\".join(f\\"{{os.path.basename(p)}}\\\\t{{ts[i] if i<len(ts) else i*30}}\\"'
                f' for i,p in enumerate(ss)))\n'
                f'print(f\\"截圖完成：{{len(ss)}} 張\\")'
                f'"'
            )
            cmd = ["bash", "-c", ffmpeg_cmd + " && " + ts_cmd]

    elif step == "descriptions":
        cmd = [VENV_PYTHON, os.path.join(SCRIPTS_DIR, "04_describe_screenshots.py"), name]

    elif step == "timeline":
        cmd = [VENV_PYTHON, os.path.join(SCRIPTS_DIR, "05_merge_timeline.py"), name]

    else:
        return False

    return run_proc(cmd, name, step, env=env)


# ── 影片掃描 ───────────────────────────────────────────────────────────────
def discover(video_dir: str, status: dict) -> int:
    new = 0
    for path in sorted(Path(video_dir).iterdir()):
        if not path.is_file():
            continue
        if any(s in str(path) for s in SKIP_PATTERNS):
            continue
        if path.suffix.lower() not in VIDEO_EXTS:
            continue
        name = path.stem
        if name not in status["videos"]:
            status["videos"][name] = {
                "path": str(path),
                "duration_seconds": get_duration(str(path)),
                "status": "pending",
                "steps_done": [],
                "started_at": None,
                "completed_at": None,
                "error": None,
                "processing_seconds": None,
            }
            new += 1
        else:
            status["videos"][name]["path"] = str(path)
    status["video_dir"] = video_dir
    status["last_scan"] = datetime.now().isoformat()
    recount(status)
    return new


def build_queue(status: dict) -> list:
    q = [(n, v) for n, v in status["videos"].items()
         if v["status"] in ("pending", "processing", "pipeline_done", "writing_summary")]
    q.sort(key=lambda x: (
        x[1].get("duration_seconds") is None,
        x[1].get("duration_seconds") or 999999
    ))
    return q


# ── 單支影片處理 ───────────────────────────────────────────────────────────
def process_video(name: str, info: dict, status: dict) -> bool:
    steps = ["audio", "transcript", "screenshots", "descriptions", "timeline"]
    info["status"] = "processing"
    info["started_at"] = info.get("started_at") or datetime.now().isoformat()
    status["current"] = {"video": name, "step": 0, "step_name": "",
                         "started_at": datetime.now().isoformat()}
    atomic_save(status, STATUS_FILE)

    for i, step in enumerate(steps, 1):
        if _interrupted or _force_quit:
            info["status"] = "pending"
            status["current"] = None
            recount(status)
            atomic_save(status, STATUS_FILE)
            return False

        if step_done(step, name):
            if step not in info["steps_done"]:
                info["steps_done"].append(step)
            print(f"  ✓ Step {i}/5 {STEP_NAMES[step]}（已完成，跳過）")
            continue

        if step == "descriptions" and not ollama_ok():
            print(f"  ⚠️  Step {i}/5 Ollama 未啟動，跳過截圖描述")
            continue

        print(f"  ▶ Step {i}/5 {STEP_NAMES[step]}...")
        status["current"]["step"] = i
        status["current"]["step_name"] = STEP_NAMES[step]
        atomic_save(status, STATUS_FILE)

        ok = run_step(step, name, info["path"])

        if _force_quit or (_interrupted and not ok):
            info["status"] = "pending"
            status["current"] = None
            recount(status)
            atomic_save(status, STATUS_FILE)
            return False

        if not ok:
            print(f"  ❌ Step {i}/5 失敗，略過此影片（詳見 tmp/{name}/step_{step}.log）")
            info["status"] = "error"
            info["error"] = f"step_{step} failed"
            status["current"] = None
            recount(status)
            atomic_save(status, STATUS_FILE)
            return False

        print(f"  ✅ Step {i}/5 {STEP_NAMES[step]} 完成")
        if step not in info["steps_done"]:
            info["steps_done"].append(step)
        atomic_save(status, STATUS_FILE)

    # ── Step 6：Claude Code 生成知識摘要 ──────────────────────────────────
    timeline_path = os.path.join(BASE_DIR, "tmp", name, "combined_timeline.txt")
    summary_path  = str(Path(info["path"]).parent / f"{name}_summary.md")

    # 若摘要已存在（resume 進來），直接確認完成
    if summary_done(name, info["path"]):
        print(f"  ✓ Step 6/6 {STEP_NAMES['summary']}（已完成，跳過）")
    else:
        # 印出 timeline 給 Claude Code 讀取
        print(f"\n{'═'*60}")
        print(f"  ▶ Step 6/6 {STEP_NAMES['summary']}")
        print(f"{'─'*60}")
        if os.path.exists(timeline_path):
            with open(timeline_path, encoding="utf-8") as f:
                print(f.read())
        else:
            print("  ⚠️  找不到 combined_timeline.txt")
        print(f"{'═'*60}")
        print(f"  📌 請將摘要寫入：{summary_path}")
        print(f"{'═'*60}\n")

        info["status"] = "writing_summary"
        status["current"] = {"video": name, "step": 6,
                             "step_name": STEP_NAMES["summary"],
                             "started_at": datetime.now().isoformat()}
        recount(status)
        atomic_save(status, STATUS_FILE)
        notify()  # 提醒 Claude Code 該行動了

        # 輪詢等待 summary.md 出現
        poll_start = time.time()
        while True:
            if _interrupted or _force_quit:
                # 中斷時退回 pipeline_done，保留 tmp 暫存
                info["status"] = "pipeline_done"
                status["current"] = None
                recount(status)
                atomic_save(status, STATUS_FILE)
                return False

            if summary_done(name, info["path"]):
                print(f"  ✅ Step 6/6 {STEP_NAMES['summary']} 完成")
                break

            elapsed = time.time() - poll_start
            if elapsed > SUMMARY_TIMEOUT:
                print(f"  ⏰ 等待摘要超時（{SUMMARY_TIMEOUT//60} 分鐘），"
                      f"影片保留為 pipeline_done 狀態")
                info["status"] = "pipeline_done"
                status["current"] = None
                recount(status)
                atomic_save(status, STATUS_FILE)
                return False

            time.sleep(SUMMARY_POLL_INTERVAL)

    # ── 全部完成 ────────────────────────────────────────────────────────────
    end = datetime.now()
    info["status"] = "completed"
    info["completed_at"] = end.isoformat()
    try:
        start = datetime.fromisoformat(info["started_at"])
        info["processing_seconds"] = (end - start).total_seconds()
        times = [v["processing_seconds"] for v in status["videos"].values()
                 if v.get("processing_seconds")]
        if times:
            status["avg_seconds_per_video"] = sum(times) / len(times)
    except Exception:
        pass

    # 清除暫存目錄
    tmp_path = os.path.join(BASE_DIR, "tmp", name)
    if os.path.exists(tmp_path):
        shutil.rmtree(tmp_path)
        print(f"  🗑️  暫存已清除：{tmp_path}")

    status["current"] = None
    recount(status)
    atomic_save(status, STATUS_FILE)
    return True


# ── 報告 ───────────────────────────────────────────────────────────────────
def print_report(status: dict, title="狀態報告"):
    s = status["stats"]
    avg = status.get("avg_seconds_per_video")
    remaining = s["pending"] + s["pipeline_done"]
    print(f"\n{'═'*56}")
    print(f"  {title}")
    print(f"{'═'*56}")
    print(f"  影片目錄  ：{status.get('video_dir','')}")
    print(f"  總計      ：{s['total']} 支")
    print(f"  ✅ 已完成 ：{s['completed']} 支")
    print(f"  ⚙️  等待摘要：{s['pipeline_done']} 支")
    print(f"  ⏳ 待處理 ：{s['pending']} 支")
    print(f"  ❌ 錯誤   ：{s['errors']} 支")
    if avg and remaining > 0:
        eta = timedelta(seconds=int(avg * remaining))
        print(f"  🕐 預估剩餘：{eta}（平均 {avg/60:.0f} 分鐘/支）")
    print(f"{'═'*56}\n")


# ── 主程式 ────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="批次影片 Pipeline（Step 1-6）")
    ap.add_argument("--dir", default=DEFAULT_DIR, help="影片目錄")
    ap.add_argument("--count", type=int, help="最多處理幾支")
    ap.add_argument("--hours", type=float, help="時間上限（小時）")
    ap.add_argument("--minutes", type=float, help="時間上限（分鐘）")
    ap.add_argument("--scan-only", action="store_true", help="只掃描統計，不處理")
    args = ap.parse_args()

    if not os.path.exists(args.dir):
        print(f"❌ 找不到影片目錄：{args.dir}")
        print("   請確認外接硬碟已掛載，或用 --dir 指定路徑")
        sys.exit(1)

    status = load_status()
    print("🔍 掃描影片目錄...")
    new = discover(args.dir, status)
    atomic_save(status, STATUS_FILE)
    if new:
        print(f"   發現 {new} 支新影片")

    print_report(status, "掃描報告")

    if args.scan_only:
        return

    time_limit = None
    if args.hours:
        time_limit = args.hours * 3600
    elif args.minutes:
        time_limit = args.minutes * 60

    queue = build_queue(status)
    if not queue:
        print("✅ 沒有待處理的影片。")
        return

    print(f"📋 佇列：{len(queue)} 支待處理（短影片優先）")
    if args.count:
        print(f"   本次最多：{args.count} 支")
    if time_limit:
        print(f"   時間上限：{time_limit/60:.0f} 分鐘")
    print()

    start_time = time.time()
    done = 0

    for name, info in queue:
        if args.count and done >= args.count:
            print(f"\n✅ 已達數量上限（{args.count} 支）")
            break
        if time_limit and (time.time() - start_time) >= time_limit:
            print(f"\n✅ 已達時間上限")
            break
        if _interrupted or _force_quit:
            print(f"\n⏸  已暫停。重新執行同樣指令可從此處繼續。")
            break

        dur = info.get("duration_seconds")
        dur_str = f"{dur/60:.0f} 分鐘" if dur else "時長未知"
        print(f"{'─'*56}")
        print(f"▶ [{done+1}] {name}  ({dur_str})")

        ok = process_video(name, info, status)
        recount(status)
        atomic_save(status, STATUS_FILE)
        done += 1

        if ok:
            elapsed = time.time() - start_time
            print(f"🎉 已完成！（本次累計 {elapsed/60:.1f} 分鐘）")
            notify()

    print_report(status, "執行結果")


if __name__ == "__main__":
    main()
