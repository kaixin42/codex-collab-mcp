## 与 Antigravity 协作（极简口令）

- **听到“接手 / 接单 / 看下 Gemini / 照 Gemini 说的做”**：同时调用 `codex-collab` MCP 的 `collab_read(repo_path=<当前工作目录>, limit=1)` 与 `agy_read_session(conversation_id="latest", last_turns=3)`。若白板存在近期 `spec`/`handoff` 且不早于最新对话，优先以白板为准，否则结合最新对话理解上下文。用户仅说“看下 Gemini”时只读汇报，说“接手 / 接单 / 照做”时直接按方案执行，不反问频道名。
- **听到“交回去 / 发给 Gemini”**：将本次改动摘要、验证结果与待确认点精简写入 `collab_post(kind="result", repo_path=<当前工作目录>, body=...)`。
