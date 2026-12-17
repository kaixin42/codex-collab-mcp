# codex-collab-mcp

Antigravity（Gemini）与本地 Codex 桌面端/CLI 的**双向对称本地 MCP 协作桥**。日常开发**不用在两个窗口间来回“交接 / 接手”**，也不用触发 GUI/Computer Use 互相点击：直接在主窗口后台派单、自动审查、双模型盲审，并坚持**单窗口收口**。

> **单窗口收口原则**：谁在场，谁收口；被叫的一方只作为无头（headless）CLI 在后台提供执行或独立审查，严禁操作对方桌面窗口，最终只看你当前所在窗口的唯一一份结论。

## 核心用法（双向对称，日常只需记住这几句）

| 在哪里说 | 你只需要说 | 自动发生什么 |
| :--- | :--- | :--- |
| **Antigravity** | **`让 Codex 做`** | 后台派单给 Codex 执行 → 完成后 **Antigravity 自动结合 `git diff` 审查并汇报**（有问题可直接沿 `session_id` 打回续修） |
| **Codex 桌面端** | **`让 Gemini 做`** | 后台派单给 Gemini（`agy_exec --mode auto --sandbox`）执行 → 完成后 **Codex 自动结合 `git diff` 审查并汇报**（有问题可直接沿 `conversation_id` 打回续修） |
| **任意一端** | **`交叉审核`** | 自动按对象分流（代码改动 → `*_review`；方案/文档/问题 → 去偏见只读 `*_exec`）做双模型盲审，严禁 Computer Use，只在当前主窗口合并输出：**① 双方共识 ② 关键分歧 ③ 综合建议与待拍板项** |

## 到底怎么用（2 个典型场景）

1. **日常单窗口开发闭环（双向对称，推荐）**：在 **Antigravity** 说 **`让 Codex 做`**，或在 **Codex** 说 **`让 Gemini 做`** → 被叫方在后台写完代码并跑验证，当前主窗口自动核查 `git status` / `git diff` 并给出审查结果；有问题继续沿原会话打回续修，全程只盯你当前这一个窗口。
2. **随时随地双模型把关**：不管你在 **Antigravity** 还是 **Codex** 窗口干活，随时在当前窗口说 **`交叉审核`**（也可以带对象，如 `交叉审核当前改动`、`交叉审核这个方案`）→ 对方在后台无头只读盲审 → **你永远只看当前窗口这一份合并报告**，不会两边各出一份结论。

### 可选：精细指定与双窗口手动协同口令（低频）

<details>
<summary>仅在需要显式指定工具或手动跨窗口接力时使用（点击展开）</summary>

| 在哪里说 | 口令 | 说明 |
| :--- | :--- | :--- |
| **Antigravity** | `让 Codex 审` / `问下 Codex` | 显式指定走 `codex_review` 审代码，或只读 `codex_exec` 盲审方案，当前窗口收口 |
| **Codex 桌面端** | `让 Gemini 审` / `问下 Gemini` | 显式指定走 `agy_review` 审代码，或只读 `agy_exec`（`--mode plan`）盲审方案，当前窗口收口 |
| **Antigravity** | `审 Codex` / `看下 Codex` | 读取你 Codex 桌面端最新会话 + `git diff` 做核查 |
| **Antigravity** | `发给 Codex` | 将结论直接排队投递进你 Codex 桌面端最新会话 |
| **Antigravity → Codex** | `交接` → `接手` / `看下 Gemini` → `交回去` | 基于共享白板的跨窗口手动接力（移交执行权后以接棒窗口为准） |

</details>

---

## 快速安装

> **前置要求**：Codex 侧无头调用 Antigravity（`agy_exec` / `agy_review`）需本机已安装官方 Antigravity CLI（`agy`）：
> ```powershell
> irm https://antigravity.google/cli/install.ps1 | iex
> ```

### 方式一：让 AI 自动安装（推荐）

直接复制下面整段提示词，发送给 **Antigravity** 或 **Codex** 即可全自动完成克隆、依赖安装、双端注册、口令配置与测试：

```text
请帮我把 https://github.com/KX-Works/codex-collab-mcp.git 自动安装并配置为 Antigravity 与 Codex 的双向协作 MCP，按以下步骤直接执行（不要覆盖我现有的其他配置）：

1. 克隆仓库：将 https://github.com/KX-Works/codex-collab-mcp.git 克隆到我本机常用的项目目录（若已有则拉取最新），记住绝对路径 <repo-dir>。
2. 准备 Python 环境与 CLI：探测本机 Python 3.10+ 可执行文件的绝对路径 <python-exe>，并执行 `<python-exe> -m pip install -r <repo-dir>/requirements.txt`。同时检查本机是否已安装官方 `agy` CLI（Windows 默认在 `%LOCALAPPDATA%\agy\bin\agy.exe`），若未安装请提示或协助通过 `irm https://antigravity.google/cli/install.ps1 | iex` 安装并完成登录。
3. 注册到 Antigravity：读取 %USERPROFILE%\.gemini\config\mcp_config.json（若不存在则创建基础结构 {"mcpServers": {}}；若已存在则完整保留原有其他 MCP），在 mcpServers 下新增或更新 "codex-collab"：
   - command: <python-exe>（使用正斜杠或正确转义的绝对路径）
   - args: ["<repo-dir>/server.py", "--role", "antigravity"]
4. 注册到 Codex：定位本机 codex 可执行文件（Windows 微软商店版若不在 PATH，可通过 PowerShell `(Get-AppxPackage OpenAI.Codex | Select-Object -First 1).InstallLocation` 或注册表 AppModel Packages 查找并拼接 app\resources\codex.exe），若已有同名配置先确认后执行：
   `codex mcp add codex-collab -- <python-exe> <repo-dir>/server.py --role codex`
   并用 `codex mcp get codex-collab` 确认状态为 enabled。
5. 配置极简口令与分档模型模板：
   - 将 <repo-dir>/examples/antigravity-skill.md 复制为 %USERPROFILE%\.gemini\config\skills\codex-collab\SKILL.md。
   - 检查 %USERPROFILE%\.codex\AGENTS.md，保留原有全部内容，仅在未包含 `## 与 Antigravity 协作` 时将 <repo-dir>/examples/codex-agents-snippet.md 追加到文件末尾。
   - 可选：若 <repo-dir>/config.json 不存在，可将 <repo-dir>/config.example.json 复制为 <repo-dir>/config.json 后按本机模型调整（已有则保留不覆盖）。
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

### 1. 共享白板与配置（双端共用）
- `collab_post`：发布结构化交接单、方案、审查意见或讨论观点（`spec` / `handoff` / `review` / `opinion` / `result` / `note`）；省略 `channel` 时自动按 `repo_path` 项目名归类
- `collab_read`：读取最新白板条目；默认优先按 `repo_path` 匹配当前项目，未传或未命中时自动回退返回全局最新条目
- `collab_list_channels` / `collab_clear`：查看与清理频道
- `collab_get_config` / `collab_set_config`：查看或热更新双端在 `review`（审核/方案）与 `work`（干活执行）档位下的模型与思考强度（修改后立即生效，无需重启客户端）

### 2. Antigravity 侧专属工具（`--role antigravity`）
- `codex_list_sessions` / `codex_read_session`：直读 Codex 桌面端与 CLI 的最新或指定会话（自动过滤系统提示词与工具调用噪音）
- `codex_exec`：后台派单给 Codex 执行或讨论（支持 `session_id` 续聊与 `profile` 自动分档；`read-only` 默认 `review` 高思考，写代码默认 `work` 档）
- `codex_review`：调用 `codex exec review` 审查未提交改动、分支 diff 或指定 commit（默认 `review` 高思考档，支持单次 `model` / `reasoning_effort` 覆盖）
- `codex_queue`：直接向 Codex 桌面端某个已有会话投递一条消息

### 3. Codex 侧专属工具（`--role codex`）
- `agy_list_sessions` / `agy_read_session`：直读 Antigravity 的最新或指定对话摘要与正文
- `agy_exec`：后台无头调用本地 Antigravity CLI (`agy`) 执行修改任务或只读讨论（`mode="plan"` 默认 `review` 档，`"auto"` 配合 `sandbox=True` 默认 `work` 档；支持 `conversation_id` 续聊，不操作桌面窗口）
- `agy_review`：采集当前仓库变更（`uncommitted` / `base` / `commit`）并无头调用 `agy` 执行只读盲审（默认 `review` 档，支持单次 `model` / `effort` 覆盖）

---

## 模型与思考强度分档配置

`codex-collab-mcp` 按**“评审/出方案用高思考，干活执行按需降档”**自动选档，且支持**热加载**（修改后下次调用立即生效，无需重启 Antigravity 或 Codex）：

### 1. 自动选档规则

| 档位 | 适用场景 | 对应口令与工具 |
| :--- | :--- | :--- |
| **`review`（高思考档）** | 代码审查、交叉盲审、出方案/分析问题 | `交叉审核`、`让 Codex 审`、`问下 Codex`、`让 Gemini 审`、`问下 Gemini`；以及 `codex_review`、`agy_review`、`codex_exec(..., sandbox="read-only")`、`agy_exec(..., mode="plan")` |
| **`work`（干活执行档）** | 派活写代码、改文件、跑测试 | `让 Codex 做`、`让 Gemini 做`；以及 `codex_exec`（非 `read-only`）、`agy_exec(..., mode="auto")` |

### 2. 配置文件示例（`config.json`）

将仓库内的 [config.example.json](config.example.json) 复制为 `<repo-dir>/config.json`（已被 `.gitignore` 忽略，不会误提交个人偏好）即可按端、按档自定义：

```json
{
  "codex": {
    "review": {
      "model": "",
      "effort": "max"
    },
    "work": {
      "model": "",
      "effort": "high"
    }
  },
  "agy": {
    "review": {
      "model": "gemini-4-neon-xhigh",
      "effort": ""
    },
    "work": {
      "model": "gemini-4-neon-high",
      "effort": ""
    }
  }
}
```

#### 参数说明与避坑提示
- **`codex`**：
  - `model`：留空 `""` 时走 Codex CLI 内置默认模型；可按需指定你账号可用的模型（如 `gpt-6.3-astra`、`gpt-5.4` 等），将通过 `-m` 透传。
  - `effort`：支持 `low`、`medium`、`high`、`max`（通过 `-c model_reasoning_effort=...` 透传）。
- **`agy`**：
  - 可在终端运行 `agy models` 查看当前账号全部可用模型 ID。
  - **重要避坑**：带思考等级后缀的模型 ID（如 `gemini-4-neon-xhigh`、`gemini-4-neon-high`）以及编排模型（如 `gemini-pro-orchestrator-neon`）已经内置思考策略，**`effort` 必须留空 `""`**；如果同时传 `--effort`，`agy` CLI 会报错 `--effort is not supported`。只有选择不带后缀的模型 ID 时才需要填写 `effort`。

### 3. 三种控制方式与优先级

优先级：**单次口头指定 > `config.json` 对应档位 > 内置默认值**。

- **口头查看 / 热改配置**（自动调用 `collab_get_config` / `collab_set_config`，立刻生效）：
  - `查看模型配置`
  - `把 Codex 审核思考强度设为 max`
  - `把 Gemini 干活模型改为 gemini-4-neon-high`
- **直接编辑文件**：修改 `<repo-dir>/config.json` 保存即可，下一次调用自动读取。
- **单次临时覆盖**（不改全局配置）：
  - `用 max 交叉审核当前改动`
  - `让 Codex 用 gpt-6.3-astra、medium 思考做：...`

---

## 环境变量说明

| 环境变量 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `CODEX_EXE` | 手动指定 `codex.exe` 可执行文件路径 | 自动从注册表 / Appx / WindowsApps 动态定位 |
| `AGY_EXE` | 手动指定 `agy.exe` 可执行文件路径 | 自动从 `PATH` / `%LOCALAPPDATA%\agy\bin\agy.exe` 定位 |
| `AI_COLLAB_CONFIG` | 分档模型配置文件 `config.json` 路径覆盖 | `<repo-dir>/config.json`（已在 `.gitignore` 中忽略） |
| `AI_COLLAB_DATA_DIR` | 共享白板 `board.json` 存储目录 | `<repo-dir>/data`（已在 `.gitignore` 中忽略） |
| `CODEX_SESSIONS_DIR` | Codex 会话目录覆盖 | `%USERPROFILE%\.codex\sessions` |
| `AGY_BRAIN_DIR` | Antigravity 会话脑目录覆盖 | `%USERPROFILE%\.gemini\antigravity\brain` |

## 测试验证

```bash
python tests/test_server.py
```

---

Made by [KX Works](https://kxworks.dev) · MIT License
