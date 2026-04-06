#!/usr/bin/env python3
"""
status_dashboard.py — 批次處理狀態監控

用法：
  python3 status_dashboard.py           # 印一次後退出
  python3 status_dashboard.py --watch   # 每 5 秒自動更新
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR    = os.environ.get("VIDEO_SUMMARY_DIR",
                             str(Path.home() / "Developer" / "videoSummary"))
STATUS_FILE = os.path.join(BASE_DIR, "batch_status.json")
REFRESH_SEC = 5

# ── Rich（選用）────────────────────────────────────────────────────────────
try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich import box
    HAS_RICH = True
    console = Console()
except ImportError:
    HAS_RICH = False


def load_status() -> dict | None:
    if not os.path.exists(STATUS_FILE):
        return None
    try:
        with open(STATUS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    td = timedelta(seconds=int(seconds))
    h, rem = divmod(td.seconds, 3600)
    m, s = divmod(rem, 60)
    if td.days:
        return f"{td.days}天 {h:02d}:{m:02d}:{s:02d}"
    return f"{h:02d}:{m:02d}:{s:02d}"


def elapsed_since(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        delta = datetime.now() - datetime.fromisoformat(iso)
        return fmt_duration(delta.total_seconds())
    except Exception:
        return ""


def recent_videos(status: dict, state: str, n: int) -> list:
    """取最近 n 支指定狀態的影片（依 completed_at 或 started_at 排序）"""
    matched = [
        (name, info) for name, info in status["videos"].items()
        if info["status"] == state
    ]
    matched.sort(
        key=lambda x: x[1].get("completed_at") or x[1].get("started_at") or "",
        reverse=True
    )
    return matched[:n]


# ── Rich 顯示 ─────────────────────────────────────────────────────────────
def render_rich(status: dict):
    console.clear()
    s = status["stats"]
    avg = status.get("avg_seconds_per_video")
    remaining = s["pending"] + s["pipeline_done"]

    # ── 總覽 Panel ─────────────────────────────────────────────────────────
    eta_str = ""
    if avg and remaining > 0:
        eta_str = f"\n  🕐 預估剩餘：{fmt_duration(avg * remaining)}（平均 {avg/60:.0f} 分/支）"

    overview = (
        f"  📊  總計 [bold]{s['total']}[/bold] 支  |  "
        f"✅ 已完成 [green]{s['completed']}[/green]  |  "
        f"⚙️  等待摘要 [yellow]{s['pipeline_done']}[/yellow]  |  "
        f"⏳ 待處理 [cyan]{s['pending']}[/cyan]  |  "
        f"❌ 錯誤 [red]{s['errors']}[/red]"
        f"{eta_str}"
    )
    console.print(Panel(overview, title="Video Summary Pipeline", border_style="blue"))

    # ── 目前處理中 ─────────────────────────────────────────────────────────
    cur = status.get("current")
    if cur and cur.get("video"):
        step_str = f"Step {cur['step']}/5：{cur['step_name']}" if cur.get("step_name") else ""
        elapsed = elapsed_since(cur.get("started_at"))
        cur_text = f"  📹  [bold]{cur['video']}[/bold]\n  {step_str}  已耗時 {elapsed}"
        console.print(Panel(cur_text, title="⚙️  處理中", border_style="yellow"))
    else:
        console.print(Panel("  （目前沒有進行中的工作）", title="⚙️  處理中", border_style="dim"))

    # ── 最近完成 ───────────────────────────────────────────────────────────
    recent = recent_videos(status, "completed", 5)
    if not recent:
        recent_pdone = recent_videos(status, "pipeline_done", 5)
        recent = recent_pdone
        label = "⚙️  最近 Pipeline 完成（等待摘要）"
    else:
        label = "✅ 最近完成"

    if recent:
        t = Table(box=box.SIMPLE, show_header=True, header_style="bold")
        t.add_column("影片名稱", style="green")
        t.add_column("時長", justify="right")
        t.add_column("處理耗時", justify="right")
        t.add_column("完成時間")
        for name, info in recent:
            dur = f"{info['duration_seconds']/60:.0f} 分" if info.get("duration_seconds") else "—"
            proc = fmt_duration(info.get("processing_seconds"))
            comp = (info.get("completed_at") or "")[:16].replace("T", " ")
            t.add_row(name[:50], dur, proc, comp)
        console.print(Panel(t, title=label, border_style="green"))

    # ── 最近錯誤 ───────────────────────────────────────────────────────────
    errors = recent_videos(status, "error", 3)
    if errors:
        t = Table(box=box.SIMPLE, show_header=True, header_style="bold")
        t.add_column("影片名稱", style="red")
        t.add_column("錯誤原因")
        for name, info in errors:
            t.add_row(name[:50], info.get("error") or "—")
        console.print(Panel(t, title="❌ 錯誤", border_style="red"))

    console.print(f"[dim]最後更新：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  "
                  f"狀態檔：{STATUS_FILE}[/dim]")


# ── 純文字顯示 ────────────────────────────────────────────────────────────
def render_text(status: dict):
    s = status["stats"]
    avg = status.get("avg_seconds_per_video")
    remaining = s["pending"] + s["pipeline_done"]

    print("=" * 56)
    print("  Video Summary Pipeline — 狀態")
    print("=" * 56)
    print(f"  影片目錄  ：{status.get('video_dir', '')}")
    print(f"  總計      ：{s['total']} 支")
    print(f"  ✅ 已完成 ：{s['completed']} 支")
    print(f"  ⚙️  等待摘要：{s['pipeline_done']} 支")
    print(f"  ⏳ 待處理 ：{s['pending']} 支")
    print(f"  ❌ 錯誤   ：{s['errors']} 支")
    if avg and remaining > 0:
        print(f"  🕐 預估剩餘：{fmt_duration(avg * remaining)}（平均 {avg/60:.0f} 分/支）")
    print("-" * 56)

    cur = status.get("current")
    if cur and cur.get("video"):
        step_str = f"Step {cur['step']}/5：{cur['step_name']}" if cur.get("step_name") else ""
        elapsed = elapsed_since(cur.get("started_at"))
        print(f"  ⚙️  處理中：{cur['video']}")
        print(f"     {step_str}  已耗時 {elapsed}")
    else:
        print("  （目前沒有進行中的工作）")
    print("-" * 56)

    recent = recent_videos(status, "completed", 5) or recent_videos(status, "pipeline_done", 5)
    if recent:
        print("  最近完成：")
        for name, info in recent:
            dur = f"{info['duration_seconds']/60:.0f}分" if info.get("duration_seconds") else "?"
            proc = fmt_duration(info.get("processing_seconds"))
            print(f"    ✓ {name[:45]}  ({dur}, 耗時 {proc})")

    errors = recent_videos(status, "error", 3)
    if errors:
        print("  最近錯誤：")
        for name, info in errors:
            print(f"    ✗ {name[:45]}  {info.get('error','')}")

    print(f"  更新時間：{datetime.now().strftime('%H:%M:%S')}")
    print("=" * 56)


def render(status: dict):
    if HAS_RICH:
        render_rich(status)
    else:
        render_text(status)


# ── 主程式 ────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="批次處理狀態監控")
    ap.add_argument("--watch", action="store_true",
                    help=f"每 {REFRESH_SEC} 秒自動更新（Ctrl+C 退出）")
    args = ap.parse_args()

    if not os.path.exists(STATUS_FILE):
        print(f"找不到狀態檔：{STATUS_FILE}")
        print("請先執行：python3 batch_runner.py --scan-only")
        sys.exit(1)

    if args.watch:
        try:
            while True:
                status = load_status()
                if status:
                    render(status)
                else:
                    print("無法讀取狀態檔")
                time.sleep(REFRESH_SEC)
        except KeyboardInterrupt:
            print("\n已退出監控。")
    else:
        status = load_status()
        if status:
            render(status)
        else:
            print("無法讀取狀態檔")


if __name__ == "__main__":
    main()
