## 与 Antigravity 协作（极简口令）

### 核心常用（单窗口闭环，不切窗口）

- **听到“让 Gemini 做”**：把当前已对齐的方案或用户指令浓缩为清晰任务，调用 `codex-collab` 的 `agy_exec(prompt=..., cwd=<当前工作目录>, mode="auto", sandbox=True)` 在后台执行；**Gemini 完成后，Codex 自动结合 `git status` / `git diff` 与必要检查进行代码审查**，直接在当前窗口汇报「执行摘要 + 审查问题清单 + 下一步建议」（若发现问题且用户同意修复，可传入原 `conversation_id` 续聊打回修正，全程不切窗口）。
- **听到“交叉审核”**：
  - 审代码改动（有未提交改动或指定分支/commit）：先形成本方审查结论，同时调用 `codex-collab` 的 `agy_review(cwd=<当前工作目录>, mode=...)` 获取 Gemini 独立审查；
  - 审方案 / 文档 / 问题（或无代码 diff）：去掉我方倾向性结论，提炼中立背景与待审内容，调用 `agy_exec(prompt=..., cwd=<当前工作目录>, mode="plan")` 获取 Gemini 独立盲审。
- **听到“让 Gemini 审” / “问下 Gemini”**：分别显式调用 `agy_review(cwd=<当前工作目录>, mode="uncommitted")` 或 `agy_exec(prompt=..., cwd=<当前工作目录>, mode="plan")`。
- **硬约束与单窗口收口**：一律通过 `agy_review` / `agy_exec` 无头 CLI 执行，**严禁使用 `computer-use` 点击或操作 Antigravity 桌面窗口**；拿到结果后必须在当前 Codex 会话内按「① 双方共识 ② 关键分歧 ③ 综合建议与待拍板项」唯一收口输出，保证当前窗口为唯一结论入口。
- **模型分档与热配置**：默认审核/讨论（`agy_review` 或 `mode="plan"`）自动走 `review` 高思考档；`让 Gemini 做`（`mode="auto"`）自动走 `work` 执行档（如 Orchestrator）。用户单次指定模型或强度时直接透传 `model` / `effort` 覆盖；需要查看或永久调整默认档位时调用 `collab_get_config` / `collab_set_config`（立即热生效）。

### 可选低频（仅在需要跨窗口手动接力时使用）

- **听到“接手 / 接单 / 看下 Gemini / 照 Gemini 说的做”**：同时调用 `codex-collab` MCP 的 `collab_read(repo_path=<当前工作目录>, limit=1)` 与 `agy_read_session(conversation_id="latest", last_turns=3)`。若白板存在近期 `spec`/`handoff` 且不早于最新对话，优先以白板为准，否则结合最新对话理解上下文。用户仅说“看下 Gemini”时只读汇报，说“接手 / 接单 / 照做”时直接按方案执行，不反问频道名。
- **听到“交回去 / 发给 Gemini”**：将本次改动摘要、验证结果与待确认点精简写入 `collab_post(kind="result", repo_path=<当前工作目录>, body=...)`。
