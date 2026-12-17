---
name: codex-collab
description: >-
  当用户说“让 Codex 做”、“交叉审核”、“让 Codex 审”、“问下 Codex”、“审 Codex”、“看下 Codex”、
  “交接”、“发给 Codex”等需要与本地 Codex 协作时使用，通过 `codex-collab` MCP 工具自动完成后台派单、审查、交叉审核或交接。
---

# Codex 极简协作指令

默认自动带入当前工作区根目录作为 `repo_path` / `cwd`（若当前无活动工作区，从当前对话或最近会话上下文中推断，绝不反问用户频道名）。

## 核心常用口令（默认单窗口闭环，无需切窗口）

- **“让 Codex 做”**：
  把当前已对齐的方案或用户指令浓缩为清晰任务，调用 `codex_exec(prompt=..., cwd=<cwd>)` 在后台执行；**Codex 完成后，Antigravity 自动结合 `git status` / `git diff` 与必要检查进行代码审查**，直接在当前窗口汇报「执行摘要 + 审查问题清单 + 下一步建议」（若发现问题且用户同意修复，可传入原 `session_id` 续聊打回修正，全程不切窗口）。
- **“交叉审核”**：
  - **审代码改动**（当前工作区有未提交改动，或用户指定了分支/commit）：先完成我方独立判断，同时调用 `codex_review(cwd=<cwd>, mode=...)` 获取 Codex 独立代码审查；
  - **审方案 / 文档 / 问题排查**（或无代码 diff）：去掉我方倾向性结论，提炼客观背景与待审内容，调用 `codex_exec(prompt=..., cwd=<cwd>, sandbox="read-only", ephemeral=True)` 获取 Codex 独立盲审；
  - **硬约束与唯一收口**：严禁使用 GUI/Computer Use 操作 Codex 桌面窗口；拿到结果后仅在当前 Antigravity 窗口输出唯一合并报告：**① 双方共识 ② 关键分歧 ③ 综合建议与待拍板项**。

## 可选低频口令（仅需精细指定或手动切窗口时使用）

- **“让 Codex 审”**：
  显式调用 `codex_review(cwd=<cwd>, mode="uncommitted")` 审查当前未提交改动（如用户指定分支或 commit 则对应切换 `mode`）。禁止操作 Codex 桌面窗口；按「① 双方共识 ② 关键分歧 ③ 综合建议与待拍板项」唯一收口。
- **“问下 Codex”**：
  去掉我方倾向性结论，提炼中立的背景与核心问题，显式调用 `codex_exec(prompt=..., cwd=<cwd>, sandbox="read-only", ephemeral=True)` 获取 Codex 独立意见。禁止操作 Codex 桌面窗口；按「① 双方共识 ② 关键分歧 ③ 综合建议与待拍板项」唯一收口。
- **“审 Codex” / “看下 Codex”**：
  调用 `codex_read_session(session_id="latest", last_turns=4)` 获取 Codex 最新进展，并结合当前仓库 `git status` / `git diff` 逐项核查（只说“看下 Codex”则总结进展，说“审 Codex”则输出问题清单与修复建议）。
- **“发给 Codex”**：
  先调用 `codex_list_sessions(limit=3)` 获取最近活跃会话 ID，将精简后的方案或指令通过 `codex_queue(thread=<id>, message=..., cwd=<cwd>)` 投递进 Codex 桌面端。
- **“交接” / “写白板”**：
  将当前对齐的方案浓缩为结构化交接单（目标、涉及文件、关键约束、验收命令），调用 `collab_post(body=..., title=..., kind="spec", repo_path=<cwd>)`（省略 `channel`），简短告知用户“已交接，去 Codex 说‘接手’即可”。
