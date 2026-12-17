## 与 Antigravity 协作（极简口令）

- **听到“接手 / 接单 / 看下 Gemini / 照 Gemini 说的做”**：同时调用 `codex-collab` MCP 的 `collab_read(repo_path=<当前工作目录>, limit=1)` 与 `agy_read_session(conversation_id="latest", last_turns=3)`。若白板存在近期 `spec`/`handoff` 且不早于最新对话，优先以白板为准，否则结合最新对话理解上下文。用户仅说“看下 Gemini”时只读汇报，说“接手 / 接单 / 照做”时直接按方案执行，不反问频道名。
- **听到“交回去 / 发给 Gemini”**：将本次改动摘要、验证结果与待确认点精简写入 `collab_post(kind="result", repo_path=<当前工作目录>, body=...)`。
- **听到“让 Gemini 审 / 交叉审核”**：调用 `codex-collab` 的 `agy_review(cwd=<当前工作目录>, mode="uncommitted")`（若指定分支或 commit 则对应切换 `mode`）。
- **听到“问下 Gemini”**：去掉我方倾向性结论，提炼中立背景与核心问题，调用 `agy_exec(prompt=..., cwd=<当前工作目录>, mode="plan")` 获取 Gemini 独立意见。
- **硬约束与单窗口收口**：交叉审核或询问 Gemini 一律通过 `agy_review` / `agy_exec` 无头 CLI 执行，**严禁使用 `computer-use` 点击或操作 Antigravity 桌面窗口**；拿到结果后必须在当前 Codex 会话内按「双方共识 / 关键分歧 / 综合建议与待拍板项」统一汇总输出，保证当前窗口为唯一结论入口。
