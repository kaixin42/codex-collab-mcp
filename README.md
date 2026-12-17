# codex-collab-mcp

Antigravity（Gemini）与本地 Codex 桌面端/CLI 的**双向对称本地 MCP 协作桥**。无需在两个窗口之间反复复制粘贴或通过 GUI/Computer Use 互相点击，通过“极简口令 + 共享白板 + 对话直读 + 双向无头 CLI 编排”实现**单窗口收口**的低损耗协作。

> **单窗口收口原则**：谁在场，谁收口；被叫的一方只作为无头（headless）CLI 在后台提供独立审查或意见，严禁操作对方桌面窗口，最终仅由当前主窗口统一合并输出「双方共识 / 关键分歧 / 综合建议」。

## 极简 2~4 字口令速查

| 在哪里说 | 你只需要打这几个字 | 自动发生什么 |
| :--- | :--- | :--- |
| **Antigravity** | **`交接`** | 自动把当前方案浓缩发到白板（绑定当前项目路径，无需报频道名） |
| **Codex 桌面端** | **`接手`** / **`接单`** | 自动读取白板或 Antigravity 最新对话，按方案开始执行 |
| **Codex 桌面端** | **`看下 Gemini`** | 只读总结 Antigravity 最新对话/方案，不动手改代码 |
| **Codex 桌面端** | **`交回去`** | 自动把本次改动摘要和验证结果写回白板 |
| **Codex 桌面端** | **`让 Gemini 审`** / **`问下 Gemini`** | 后台无头调用 `agy_review` / `agy_exec`（`--mode plan` 只读），并在 Codex 当前窗口统一收口 |
| **Antigravity** | **`审 Codex`** / **`看下 Codex`** | 自动读取 Codex 最新会话 + `git diff` 做审查 |
| **Antigravity** | **`发给 Codex`** | 把当前结论直接排队投递进你 Codex 桌面端最新会话 |
| **Antigravity** | **`让 Codex 做`** / **`让 Codex 审`** | 不切窗口，直接后台调用 `codex_exec` / `codex_review` |
| **Antigravity** | **`问下 Codex`** | 以中立问题描述调 `codex_exec`（只读）盲审获取独立意见，并在当前窗口统一收口 |

---

## 快速安装

### 方式一：让 AI 自动安装（推荐）

直接复制下面整段提示词，发送给 **Antigravity** 或 **Codex** 即可全自动完成克隆、依赖安装、双端注册、口令配置与测试：

```text
请帮我把 https://github.com/KX-Works/codex-collab-mcp.git 自动安装并配置为 Antigravity 与 Codex 的双向协作 MCP，按以下步骤直接执行（不要覆盖我现有的其他配置）：

1. 克隆仓库：将 https://github.com/KX-Works/codex-collab-mcp.git 克隆到我本机常用的项目目录（若已有则拉取最新），记住绝对路径 <repo-dir>。
2. 准备 Python 环境：探测本机 Python 3.10+ 可执行文件的绝对路径 <python-exe>，并执行 `<python-exe> -m pip install -r <repo-dir>/requirements.txt`。
3. 注册到 Antigravity：读取 %USERPROFILE%\.gemini\config\mcp_config.json（若不存在则创建基础结构 {"mcpServers": {}}；若已存在则完整保留原有其他 MCP），在 mcpServers 下新增或更新 "codex-collab"：
   - command: <python-exe>（使用正斜杠或正确转义的绝对路径）
   - args: ["<repo-dir>/server.py", "--role", "antigravity"]
4. 注册到 Codex：定位本机 codex 可执行文件（Windows 微软商店版若不在 PATH，可通过 PowerShell `(Get-AppxPackage OpenAI.Codex | Select-Object -First 1).InstallLocation` 或注册表 AppModel Packages 查找并拼接 app\resources\codex.exe），若已有同名配置先确认后执行：
   `codex mcp add codex-collab -- <python-exe> <repo-dir>/server.py --role codex`
   并用 `codex mcp get codex-collab` 确认状态为 enabled。
5. 配置极简口令（2~4 字触发）：
   - 将 <repo-dir>/examples/antigravity-skill.md 复制为 %USERPROFILE%\.gemini\config\skills\codex-collab\SKILL.md。
   - 检查 %USERPROFILE%\.codex\AGENTS.md，保留原有全部内容，仅在未包含 `## 与 Antigravity 协作` 时将 <repo-dir>/examples/codex-agents-snippet.md 追加到文件末尾。
6. 跑测试并汇报：运行 `<python-exe> <repo-dir>/tests/test_server.py`，确认全部通过（ALL TESTS PASSED）后向我汇报安装路径与验证结果，并提醒我刷新 Antigravity MCP 列表、重启或新开 Codex 会话使其生效。
```

### 方式二：手动安装

#### 1. 克隆仓库并安装依赖

```bash
git clone https://github.com/KX-Works/codex-collab-mcp.git
cd codex-collab-mcp
python -m pip install -r requirements.txt
```

> 说明：本工具主要面向 Windows 桌面环境，内置对微软商店版 `OpenAI.Codex` 的动态路径解析（支持随版本升级自动定位，无需写死版本号路径）。

#### 2. 注册到 Antigravity

编辑 `%USERPROFILE%\.gemini\config\mcp_config.json`，在 `mcpServers` 中添加（请将 `<repo-dir>` 替换为你的实际克隆目录，`python` 建议填写绝对路径）：

```json
{
  "mcpServers": {
    "codex-collab": {
      "command": "python",
      "args": [
        "<repo-dir>/server.py",
        "--role",
        "antigravity"
      ]
    }
  }
}
```

#### 3. 注册到 Codex 桌面端 / CLI

```bash
codex mcp add codex-collab -- python <repo-dir>/server.py --role codex
```

注册后可用 `codex mcp get codex-collab` 确认状态为 `enabled`。

#### 4. 可选：启用极简口令模板

- **Antigravity**：将 [examples/antigravity-skill.md](examples/antigravity-skill.md) 复制为 `%USERPROFILE%\.gemini\config\skills\codex-collab\SKILL.md`。
- **Codex**：将 [examples/codex-agents-snippet.md](examples/codex-agents-snippet.md) 追加到 `%USERPROFILE%\.codex\AGENTS.md` 末尾。

---

## 工具清单

### 1. 共享白板（双端共用）
- `collab_post`：发布结构化交接单、方案、审查意见或讨论观点（`spec` / `handoff` / `review` / `opinion` / `result` / `note`）；省略 `channel` 时自动按 `repo_path` 项目名归类
- `collab_read`：读取最新白板条目；默认优先按 `repo_path` 匹配当前项目，未传或未命中时自动回退返回全局最新条目
- `collab_list_channels` / `collab_clear`：查看与清理频道

### 2. Antigravity 侧专属工具（`--role antigravity`）
- `codex_list_sessions` / `codex_read_session`：直读 Codex 桌面端与 CLI 的最新或指定会话（自动过滤系统提示词与工具调用噪音）
- `codex_exec`：后台派单给 Codex 执行或讨论（支持 `session_id` 续聊，默认持久化，Codex 桌面端可直接看到）
- `codex_review`：调用 `codex exec review` 审查未提交改动、分支 diff 或指定 commit
- `codex_queue`：直接向 Codex 桌面端某个已有会话投递一条消息

### 3. Codex 侧专属工具（`--role codex`）
- `agy_list_sessions` / `agy_read_session`：直读 Antigravity 的最新或指定对话摘要与正文
- `agy_exec`：后台无头调用本地 Antigravity CLI (`agy`) 执行只读讨论或独立分析（默认 `--mode plan`，支持 `conversation_id` 续聊，不操作桌面窗口）
- `agy_review`：采集当前仓库变更（`uncommitted` / `base` / `commit`）并无头调用 `agy` 执行只读盲审，不操作桌面窗口

---

## 环境变量说明

| 环境变量 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `CODEX_EXE` | 手动指定 `codex.exe` 可执行文件路径 | 自动从注册表 / Appx / WindowsApps 动态定位 |
| `AGY_EXE` | 手动指定 `agy.exe` 可执行文件路径 | 自动从 `PATH` / `%LOCALAPPDATA%\agy\bin\agy.exe` 定位 |
| `AI_COLLAB_DATA_DIR` | 共享白板 `board.json` 存储目录 | `<repo-dir>/data`（已在 `.gitignore` 中忽略） |
| `CODEX_SESSIONS_DIR` | Codex 会话目录覆盖 | `%USERPROFILE%\.codex\sessions` |
| `AGY_BRAIN_DIR` | Antigravity 会话脑目录覆盖 | `%USERPROFILE%\.gemini\antigravity\brain` |

## 测试验证

```bash
python tests/test_server.py
```

---

Made by [KX Works](https://kxworks.dev) · MIT License
