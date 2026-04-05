#!/usr/bin/env python3
"""
用途：讀取事件流，生成結構化知識摘要 Markdown
    - 由 Claude Code 本身執行此步驟（使用 Max 訂閱，不需 API Key）
    - 輸出 {影片名稱}_summary.md 到影片同一目錄
用法：python3 06_generate_summary.py <video_name> <video_dir>
"""

import sys
import os

# ===================================================================
# 📌 CLAUDE CODE 指令：
# 執行這個腳本的目的，是請你（Claude Code）直接讀取 combined_timeline.txt
# 並根據以下格式產生 summary.md。
# 你不需要呼叫任何外部 API，直接用你的語言理解能力分析即可。
# ===================================================================

SUMMARY_TEMPLATE = """# {video_name}

> **摘要生成日期**：{date}
> **來源影片**：{video_name}.mkv

---

## 📋 Context & Background
<!-- 描述這段錄影的背景：什麼系統/環境/情境，發生在什麼工作流程中 -->


---

## 🔴 問題描述
<!-- 遇到了什麼問題或需求？錯誤訊息是什麼？在什麼情況下觸發？ -->


---

## 🔄 嘗試過的方法
<!-- 按時間順序列出曾經嘗試的解決方向和結果 -->

| 方法 | 結果 |
|------|------|
|  |  |

---

## ✅ 結論

### 解決方案
<!-- 如果有完整解決方案，在這裡描述 -->

### ⚠️ Workaround
<!-- 如果只有暫時解法，在這裡描述 -->

### ❌ 尚未解決
<!-- 如果問題未解決，說明卡在哪裡 -->

---

## 📌 Action Items / Follow-up

- [ ]

---

## 🔑 關鍵字 / 搜尋標籤
<!-- 方便日後搜尋的關鍵字：技術名詞、錯誤代碼、相關工具名稱 -->

`tag1` `tag2` `tag3`

---

## 📎 相關資源
<!-- 討論中提到的文件連結、issue、PR 等 -->

"""

def main():
    if len(sys.argv) < 3:
        print("用法：python3 06_generate_summary.py <video_name> <video_dir>")
        sys.exit(1)

    video_name = sys.argv[1]
    video_dir = sys.argv[2]

    base_dir = "/Users/jim/Developer/videoSummary"
    tmp_dir = f"{base_dir}/tmp/{video_name}"
    timeline_path = f"{tmp_dir}/combined_timeline.txt"
    output_path = f"{video_dir}/{video_name}_summary.md"

    if not os.path.exists(timeline_path):
        print(f"❌ 找不到事件流：{timeline_path}")
        sys.exit(1)

    with open(timeline_path, encoding="utf-8") as f:
        timeline_content = f.read()

    # ===================================================================
    # 📌 CLAUDE CODE：以下是你的任務
    #
    # 1. 仔細閱讀上面的 timeline_content（事件流）
    # 2. 理解整段影片討論的內容
    # 3. 根據以下格式，填寫完整的 summary.md
    #
    # 摘要格式要求：
    # - Context & Background：描述背景環境，不要流水帳
    # - 問題描述：清楚說明遇到什麼問題，包含重要的錯誤訊息原文
    # - 嘗試過的方法：用表格列出各種嘗試，標注成功/失敗/部分有效
    # - 結論：
    #   * 如果問題解決了 → 清楚描述解決方案，讓未來的人能重現
    #   * 如果只有 workaround → 標注這是暫時解法及其限制
    #   * 如果未解決 → 說明卡點和後續方向
    # - Action Items：條列未完成的事項
    # - 關鍵字：3-8 個技術標籤，方便全文搜尋
    #
    # 重要：
    # - 用繁體中文撰寫（影片是中文的）
    # - 不要寫成流水帳，要有知識整合的觀點
    # - 如果影片說話內容很少，主要依賴畫面描述來理解
    # - 關鍵錯誤訊息要完整引用
    # ===================================================================

    print(f"=== [06] 生成知識摘要：{video_name} ===")
    print(f"事件流長度：{len(timeline_content)} 字元")
    print(f"輸出路徑：{output_path}")
    print()
    print("📌 Claude Code：請讀取以下事件流，生成 summary.md")
    print("─" * 60)
    print(timeline_content[:3000])
    if len(timeline_content) > 3000:
        print(f"\n... （還有 {len(timeline_content)-3000} 字元，請讀取完整檔案）...")
        print(f"\n完整事件流路徑：{timeline_path}")
    print("─" * 60)
    print()
    print(f"請根據以上事件流，將 {output_path} 寫成完整的知識摘要。")
    print("參考模板結構：Context、問題、嘗試方法、結論、Action Items、關鍵字")

    # 寫入模板作為起點（Claude Code 需要填寫內容）
    from datetime import datetime
    template = SUMMARY_TEMPLATE.format(
        video_name=video_name,
        date=datetime.now().strftime("%Y-%m-%d")
    )
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(template)

    print(f"\n✅ 模板已建立：{output_path}")
    print("📌 請 Claude Code 填寫完整內容")

if __name__ == "__main__":
    main()
