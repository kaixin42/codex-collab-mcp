---
name: codex-collab
description: >-
  当用户说“交接”、“发给 Codex”、“审 Codex”、“看下 Codex”、“让 Codex 做”、“让 Codex 审”、
  “问下 Codex”等需要与本地 Codex 协作时使用，通过 `codex-collab` MCP 工具自动完成跨客户端交接、读取、执行或审查。
---

# Codex 极简协作指令

默认自动带入当前工作区根目录作为 `repo_path` / `cwd`（若当前无活动工作区，从当前对话或最近会话上下文中推断，绝不反问用户频道名）。

## 口令映射

- **“交接” / “写白板”**：
  将当前对齐的方案浓缩为结构化交接单（目标、涉及文件、关键约束、验收命令），调用 `collab_post(body=..., title=..., kind="spec", repo_path=<cwd>)`（省略 `channel`），简短告知用户“已交接，去 Codex 说‘接手’即可”。
- **“发给 Codex”**：
  先调用 `codex_list_sessions(limit=3)` 获取最近活跃会话 ID，将精简后的方案或指令通过 `codex_queue(thread=<id>, message=..., cwd=<cwd>)` 直接投递进 Codex 桌面端。
- **“审 Codex” / “看下 Codex”**：
  调用 `codex_read_session(session_id="latest", last_turns=4)` 获取 Codex 最新进展，并结合当前仓库 `git status` / `git diff` 逐项核查（只说“看下 Codex”则总结进展，说“审 Codex”则输出问题清单与修复建议）。
- **“让 Codex 做”**：
  直接调用 `codex_exec(prompt=..., cwd=<cwd>)` 在后台执行，完成后结合 `git diff` 核验结果再向用户汇报。
- **“让 Codex 审”**：
  直接调用 `codex_review(cwd=<cwd>, mode="uncommitted")` 审查当前未提交改动（如用户指定分支或 commit 则对应切换 `mode`）。禁止操作 Codex 桌面窗口；拿到结果后由当前 Antigravity 会话按「双方共识 / 关键分歧 / 综合建议与待拍板项」唯一收口。
- **“问下 Codex”**：
  去掉我方倾向性结论，提炼中立的背景与核心问题，调用 `codex_exec(prompt=..., cwd=<cwd>, sandbox="read-only", ephemeral=True)` 获取 Codex 独立意见。禁止操作 Codex 桌面窗口；由当前 Antigravity 会话按「双方共识 / 关键分歧 / 综合建议与待拍板项」唯一收口给用户拍板。
