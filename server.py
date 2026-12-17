"""Bidirectional local MCP bridge between Antigravity (Gemini) and Codex."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = BASE_DIR / "data"
CODEX_SESSIONS_DIR = Path.home() / ".codex" / "sessions"
DEFAULT_AGY_BRAIN_DIR = Path.home() / ".gemini" / "antigravity" / "brain"

VALID_KINDS = {"spec", "handoff", "review", "opinion", "result", "note"}
CODEX_NOISE_PREFIXES = (
    "# AGENTS.md",
    "<environment_context>",
    "<INSTRUCTIONS>",
    "<permissions",
    "<collaboration_mode>",
    "You are ",
)
USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
ADDITIONAL_META_RE = re.compile(
    r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.DOTALL
)
TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T")


def _data_dir() -> Path:
    env_dir = os.environ.get("AI_COLLAB_DATA_DIR", "").strip()
    return Path(env_dir) if env_dir else DEFAULT_DATA_DIR


def _board_path() -> Path:
    return _data_dir() / "board.json"


def _agy_brain_dir() -> Path:
    env_dir = os.environ.get("AGY_BRAIN_DIR", "").strip()
    return Path(env_dir) if env_dir else DEFAULT_AGY_BRAIN_DIR


def _codex_sessions_dir() -> Path:
    env_dir = os.environ.get("CODEX_SESSIONS_DIR", "").strip()
    return Path(env_dir) if env_dir else CODEX_SESSIONS_DIR


DEFAULT_MODEL_CONFIG: dict[str, dict[str, dict[str, str]]] = {
    "codex": {
        "review": {"model": "", "effort": "high"},
        "work": {"model": "", "effort": "medium"},
    },
    "agy": {
        "review": {"model": "", "effort": ""},
        "work": {"model": "", "effort": ""},
    },
}


def _config_path() -> Path:
    env_cfg = os.environ.get("AI_COLLAB_CONFIG", "").strip()
    return Path(env_cfg) if env_cfg else (BASE_DIR / "config.json")


def load_model_config() -> dict[str, dict[str, dict[str, str]]]:
    """Load model & reasoning effort config, merged on top of built-in defaults."""
    cfg: dict[str, dict[str, dict[str, str]]] = {
        backend: {prof: dict(vals) for prof, vals in profiles.items()}
        for backend, profiles in DEFAULT_MODEL_CONFIG.items()
    }
    path = _config_path()
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for backend in ("codex", "agy"):
                    b_val = raw.get(backend)
                    if not isinstance(b_val, dict):
                        continue
                    for prof in ("review", "work"):
                        p_val = b_val.get(prof)
                        if not isinstance(p_val, dict):
                            continue
                        if isinstance(p_val.get("model"), str):
                            cfg[backend][prof]["model"] = p_val["model"].strip()
                        if isinstance(p_val.get("effort"), str):
                            cfg[backend][prof]["effort"] = p_val["effort"].strip()
        except Exception:
            pass
    return cfg


def save_model_config(
    backend: str,
    profile: str,
    model: str | None = None,
    effort: str | None = None,
) -> dict[str, Any]:
    """Persist updated model/effort settings for a backend profile (hot-reloaded)."""
    b = (backend or "").strip().lower()
    p = (profile or "").strip().lower()
    if b not in ("codex", "agy"):
        return {"ok": False, "error": f"无效的 backend：{backend!r}（仅支持 'codex' 或 'agy'）"}
    if p not in ("review", "work"):
        return {"ok": False, "error": f"无效的 profile：{profile!r}（仅支持 'review' 或 'work'）"}

    cfg = load_model_config()
    if model is not None:
        cfg[b][p]["model"] = model.strip()
    if effort is not None:
        cfg[b][p]["effort"] = effort.strip()

    cfg_path = _config_path()
    _atomic_write_json(cfg_path, cfg)
    return {
        "ok": True,
        "config_path": str(cfg_path),
        "updated": {b: {p: cfg[b][p]}},
        "config": cfg,
    }


def _resolve_model_profile(
    backend: str,
    profile: str,
    model: str,
    effort: str,
) -> tuple[str, str, str]:
    """Resolve (effective_profile, effective_model, effective_effort)."""
    norm_profile = (profile or "").strip().lower()
    if norm_profile not in ("review", "work"):
        norm_profile = "review"
    entry = load_model_config().get(backend, {}).get(norm_profile, {})
    eff_model = (model or "").strip() or str(entry.get("model", "")).strip()
    eff_effort = (effort or "").strip() or str(entry.get("effort", "")).strip()
    return norm_profile, eff_model, eff_effort


def _utf8_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _truncate_text(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return f"{text[:max_chars]}\n\n[... 已截断，省略 {omitted} 字符，原长 {len(text)} 字符]"


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(data, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".tmp_", suffix=".json", dir=str(path.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _load_board() -> dict[str, Any]:
    path = _board_path()
    if not path.exists():
        return {"version": 1, "items": []}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("items"), list):
            return raw
    except Exception:
        pass
    return {"version": 1, "items": []}


def find_codex_exe() -> Path:
    """Locate the installed Windows Store OpenAI.Codex executable dynamically."""
    env_exe = os.environ.get("CODEX_EXE", "").strip()
    if env_exe:
        p = Path(env_exe)
        if p.is_file():
            return p

    if sys.platform == "win32":
        try:
            import winreg

            reg_path = (
                r"Software\Classes\Local Settings\Software\Microsoft"
                r"\Windows\CurrentVersion\AppModel\Repository\Packages"
            )
            candidates: list[tuple[float, str, Path]] = []
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path) as root_key:
                idx = 0
                while True:
                    try:
                        sub_name = winreg.EnumKey(root_key, idx)
                        idx += 1
                    except OSError:
                        break
                    if not sub_name.startswith("OpenAI.Codex_"):
                        continue
                    try:
                        with winreg.OpenKey(root_key, sub_name) as sub_key:
                            folder, _ = winreg.QueryValueEx(
                                sub_key, "PackageRootFolder"
                            )
                        exe = Path(folder) / "app" / "resources" / "codex.exe"
                        if exe.is_file():
                            candidates.append(
                                (exe.stat().st_mtime, sub_name, exe)
                            )
                    except OSError:
                        continue
            if candidates:
                candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
                return candidates[0][2]
        except OSError:
            pass

        ps_cmd = (
            "(Get-AppxPackage OpenAI.Codex | Select-Object -First 1).InstallLocation"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            loc = proc.stdout.strip()
            if loc:
                exe = Path(loc) / "app" / "resources" / "codex.exe"
                if exe.is_file():
                    return exe
        except Exception:
            pass

    raise RuntimeError(
        "未找到微软商店版 codex.exe，请确认已安装 OpenAI.Codex 或设置环境变量 CODEX_EXE。"
    )


# ---------------------------------------------------------------------------
# Shared Board Helpers
# ---------------------------------------------------------------------------


def _norm_repo_path(path: str) -> str:
    """Normalize repo paths across slash/case differences on Windows."""
    cleaned = (path or "").strip().replace("\\", "/").rstrip("/")
    return cleaned.lower()


def board_post(
    body: str,
    title: str = "",
    kind: str = "note",
    channel: str = "",
    from_agent: str = "",
    repo_path: str = "",
    default_agent: str = "unknown",
) -> dict[str, Any]:
    norm_kind = (kind or "note").strip().lower()
    if norm_kind not in VALID_KINDS:
        norm_kind = "note"
    clean_repo = repo_path.strip()
    norm_channel = (channel or "").strip()
    if not norm_channel:
        norm_channel = (Path(clean_repo).name if clean_repo else "") or "default"
    sender = (from_agent or default_agent or "unknown").strip()

    board = _load_board()
    item = {
        "id": uuid.uuid4().hex[:8],
        "timestamp": _now_iso(),
        "channel": norm_channel,
        "from_agent": sender,
        "kind": norm_kind,
        "title": title.strip(),
        "repo_path": clean_repo,
        "body": body,
    }
    board["items"].append(item)
    _atomic_write_json(_board_path(), board)
    return {
        "ok": True,
        "id": item["id"],
        "timestamp": item["timestamp"],
        "channel": norm_channel,
        "from_agent": sender,
        "kind": norm_kind,
        "title": item["title"],
        "body_chars": len(body),
    }


def board_read(
    channel: str = "",
    kind: str = "",
    limit: int = 5,
    max_chars_per_item: int = 8000,
    repo_path: str = "",
) -> dict[str, Any]:
    board = _load_board()
    all_items = list(board.get("items", []))
    norm_channel = (channel or "").strip()
    norm_kind = (kind or "").strip().lower()
    norm_repo = _norm_repo_path(repo_path)

    if norm_kind:
        all_items = [x for x in all_items if x.get("kind") == norm_kind]

    if norm_channel == "*":
        items = all_items
        matched_by = "all"
    elif norm_channel:
        items = [x for x in all_items if x.get("channel") == norm_channel]
        matched_by = "channel"
    elif norm_repo:
        repo_matched = [
            x for x in all_items if _norm_repo_path(str(x.get("repo_path", ""))) == norm_repo
        ]
        if repo_matched:
            items = repo_matched
            matched_by = "repo_path"
        else:
            items = all_items
            matched_by = "latest_fallback"
    else:
        items = all_items
        matched_by = "latest_fallback"

    items.reverse()
    selected = items[: max(1, limit)]
    out_items = []
    for x in selected:
        copy_x = dict(x)
        copy_x["body"] = _truncate_text(str(copy_x.get("body", "")), max_chars_per_item)
        out_items.append(copy_x)

    return {
        "channel": norm_channel or ("*" if matched_by in ("all", "latest_fallback") else Path(repo_path).name),
        "matched_by": matched_by,
        "total_matched": len(items),
        "returned": len(out_items),
        "items": out_items,
    }


def board_list_channels() -> dict[str, Any]:
    board = _load_board()
    summary: dict[str, dict[str, Any]] = {}
    for item in board.get("items", []):
        ch = item.get("channel") or "default"
        ts = item.get("timestamp") or ""
        entry = summary.setdefault(
            ch, {"channel": ch, "count": 0, "latest_timestamp": ""}
        )
        entry["count"] += 1
        if ts >= entry["latest_timestamp"]:
            entry["latest_timestamp"] = ts
    channels = sorted(
        summary.values(), key=lambda x: x["latest_timestamp"], reverse=True
    )
    return {"channels": channels, "total_items": len(board.get("items", []))}


def board_clear(channel: str = "default", item_id: str = "") -> dict[str, Any]:
    board = _load_board()
    items = list(board.get("items", []))
    before = len(items)
    target_id = item_id.strip()
    norm_channel = (channel or "default").strip()

    if target_id:
        remaining = [x for x in items if x.get("id") != target_id]
    elif norm_channel == "*":
        remaining = []
    else:
        remaining = [x for x in items if x.get("channel") != norm_channel]

    board["items"] = remaining
    _atomic_write_json(_board_path(), board)
    return {
        "ok": True,
        "removed": before - len(remaining),
        "remaining": len(remaining),
    }


# ---------------------------------------------------------------------------
# Codex Session Parsers
# ---------------------------------------------------------------------------


def _extract_codex_message_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = block.get("type", "")
        if btype in ("input_text", "output_text", "text", ""):
            txt = block.get("text")
            if isinstance(txt, str) and txt.strip():
                parts.append(txt.strip())
    return "\n".join(parts).strip()


def _clean_codex_user_text(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return ""
    for prefix in CODEX_NOISE_PREFIXES:
        if stripped.startswith(prefix):
            return ""
    return stripped


def _parse_codex_jsonl(path: Path, include_commentary: bool = False) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "session_id": "",
        "cwd": "",
        "started_at": "",
        "file_path": str(path),
        "updated_at": datetime.fromtimestamp(path.stat().st_mtime)
        .astimezone()
        .isoformat(timespec="seconds"),
    }
    messages: list[dict[str, str]] = []
    last_task_reply = ""

    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue

            entry_type = obj.get("type")
            payload = obj.get("payload")
            if not isinstance(payload, dict):
                continue

            if entry_type == "session_meta":
                sid = payload.get("id") or payload.get("session_id") or ""
                if sid and not meta["session_id"]:
                    meta["session_id"] = str(sid)
                if payload.get("cwd") and not meta["cwd"]:
                    meta["cwd"] = str(payload["cwd"])
                if payload.get("timestamp") and not meta["started_at"]:
                    meta["started_at"] = str(payload["timestamp"])

            elif entry_type == "response_item" and payload.get("type") == "message":
                role = payload.get("role")
                if role == "user":
                    txt = _clean_codex_user_text(
                        _extract_codex_message_text(payload.get("content"))
                    )
                    if txt:
                        messages.append(
                            {
                                "role": "user",
                                "text": txt,
                                "timestamp": str(obj.get("timestamp", "")),
                            }
                        )
                elif role == "assistant":
                    phase = payload.get("phase")
                    if phase == "commentary" and not include_commentary:
                        continue
                    txt = _extract_codex_message_text(payload.get("content"))
                    if txt:
                        messages.append(
                            {
                                "role": "assistant",
                                "text": txt,
                                "timestamp": str(obj.get("timestamp", "")),
                            }
                        )

            elif entry_type == "event_msg" and payload.get("type") == "task_complete":
                reply = payload.get("last_agent_message")
                if isinstance(reply, str) and reply.strip():
                    clean_reply = reply.strip()
                    last_task_reply = clean_reply
                    if not (
                        messages
                        and messages[-1]["role"] == "assistant"
                        and messages[-1]["text"] == clean_reply
                    ):
                        messages.append(
                            {
                                "role": "assistant",
                                "text": clean_reply,
                                "timestamp": str(obj.get("timestamp", "")),
                            }
                        )

    if not meta["session_id"]:
        meta["session_id"] = path.stem

    return {"meta": meta, "messages": messages, "last_task_reply": last_task_reply}


def _iter_codex_session_files() -> list[Path]:
    root = _codex_sessions_dir()
    if not root.exists():
        return []
    files = [p for p in root.rglob("*.jsonl") if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files


def _slice_last_turns(
    messages: list[dict[str, str]], last_turns: int
) -> list[dict[str, str]]:
    if last_turns <= 0 or not messages:
        return messages
    user_indices = [i for i, m in enumerate(messages) if m["role"] == "user"]
    if len(user_indices) <= last_turns:
        return messages
    start_idx = user_indices[-last_turns]
    return messages[start_idx:]


def list_codex_sessions(limit: int = 15, cwd_filter: str = "") -> dict[str, Any]:
    norm_filter = cwd_filter.strip().lower()
    results: list[dict[str, Any]] = []
    for path in _iter_codex_session_files():
        if len(results) >= max(1, limit):
            break
        parsed = _parse_codex_jsonl(path, include_commentary=False)
        meta = parsed["meta"]
        if norm_filter and norm_filter not in meta["cwd"].lower():
            continue
        user_msgs = [m["text"] for m in parsed["messages"] if m["role"] == "user"]
        assistant_msgs = [
            m["text"] for m in parsed["messages"] if m["role"] == "assistant"
        ]
        preview = _truncate_text(user_msgs[0], 180) if user_msgs else ""
        last_reply = (
            _truncate_text(
                parsed["last_task_reply"] or (assistant_msgs[-1] if assistant_msgs else ""),
                180,
            )
            if (parsed["last_task_reply"] or assistant_msgs)
            else ""
        )
        results.append(
            {
                "session_id": meta["session_id"],
                "cwd": meta["cwd"],
                "updated_at": meta["updated_at"],
                "message_count": len(parsed["messages"]),
                "preview": preview,
                "last_reply_preview": last_reply,
            }
        )
    return {"count": len(results), "sessions": results}


def read_codex_session(
    session_id: str = "latest",
    last_turns: int = 6,
    max_chars_per_msg: int = 4000,
    include_commentary: bool = False,
) -> dict[str, Any]:
    files = _iter_codex_session_files()
    if not files:
        return {"ok": False, "error": "未找到任何 Codex 会话记录。"}

    target = (session_id or "latest").strip()
    chosen_parsed: dict[str, Any] | None = None

    if target == "latest":
        chosen_parsed = _parse_codex_jsonl(files[0], include_commentary)
    else:
        target_low = target.lower()
        for path in files:
            if target_low in path.name.lower():
                parsed = _parse_codex_jsonl(path, include_commentary)
                if (
                    parsed["meta"]["session_id"].lower().startswith(target_low)
                    or target_low in path.name.lower()
                ):
                    chosen_parsed = parsed
                    break
        if chosen_parsed is None:
            for path in files[:50]:
                parsed = _parse_codex_jsonl(path, include_commentary)
                if parsed["meta"]["session_id"].lower().startswith(target_low):
                    chosen_parsed = parsed
                    break

    if chosen_parsed is None:
        return {"ok": False, "error": f"未找到匹配的 Codex 会话：{session_id}"}

    sliced = _slice_last_turns(chosen_parsed["messages"], last_turns)
    formatted = [
        {
            "role": m["role"],
            "timestamp": m["timestamp"],
            "text": _truncate_text(m["text"], max_chars_per_msg),
        }
        for m in sliced
    ]
    return {
        "ok": True,
        "meta": chosen_parsed["meta"],
        "total_messages": len(chosen_parsed["messages"]),
        "returned_messages": len(formatted),
        "messages": formatted,
    }


# ---------------------------------------------------------------------------
# Codex CLI Execution Helpers
# ---------------------------------------------------------------------------


def _parse_codex_json_events(stdout_text: str) -> tuple[str, str]:
    """Extract session/thread id and fallback agent text from `codex exec --json` stdout."""
    session_id = ""
    agent_texts: list[str] = []

    for line in stdout_text.splitlines():
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue

        for key in ("thread_id", "session_id"):
            val = ev.get(key)
            if isinstance(val, str) and val and not session_id:
                session_id = val

        item = ev.get("item")
        if isinstance(item, dict):
            itype = item.get("type")
            if itype in ("agent_message", "assistant_message", "message"):
                txt = item.get("text")
                if isinstance(txt, str) and txt.strip():
                    agent_texts.append(txt.strip())

        msg = ev.get("last_agent_message")
        if isinstance(msg, str) and msg.strip():
            agent_texts.append(msg.strip())

    return session_id, (agent_texts[-1] if agent_texts else "")


def run_codex_exec(
    prompt: str,
    cwd: str,
    session_id: str = "",
    reasoning_effort: str = "",
    model: str = "",
    profile: str = "",
    sandbox: str = "workspace-write",
    bypass_sandbox: bool = False,
    ephemeral: bool = False,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    work_dir = Path(cwd)
    if not work_dir.is_dir():
        return {"ok": False, "error": f"工作目录不存在：{cwd}"}

    codex_exe = find_codex_exe()
    inferred_profile = (
        profile.strip().lower()
        or ("review" if sandbox.strip().lower() == "read-only" else "work")
    )
    eff_profile, eff_model, eff_effort = _resolve_model_profile(
        "codex", inferred_profile, model, reasoning_effort
    )

    fd, out_name = tempfile.mkstemp(prefix="codex_out_", suffix=".txt")
    os.close(fd)
    out_path = Path(out_name)

    try:
        sid = session_id.strip()
        if not sid:
            cmd = [
                str(codex_exe),
                "exec",
                "--ignore-user-config",
                "--skip-git-repo-check",
                "-C",
                str(work_dir),
                "-o",
                str(out_path),
                "--json",
            ]
            if eff_effort:
                cmd.extend(["-c", f'model_reasoning_effort="{eff_effort}"'])
            if ephemeral:
                cmd.append("--ephemeral")
            if eff_model:
                cmd.extend(["-m", eff_model])
            if bypass_sandbox:
                cmd.append("--dangerously-bypass-approvals-and-sandbox")
            else:
                cmd.extend(["-s", sandbox.strip() or "workspace-write"])
            cmd.append("-")
        else:
            cmd = [
                str(codex_exe),
                "exec",
                "resume",
                "--ignore-user-config",
                "--skip-git-repo-check",
                "-o",
                str(out_path),
                "--json",
            ]
            if eff_effort:
                cmd.extend(["-c", f'model_reasoning_effort="{eff_effort}"'])
            if ephemeral:
                cmd.append("--ephemeral")
            if eff_model:
                cmd.extend(["-m", eff_model])
            if bypass_sandbox:
                cmd.append("--dangerously-bypass-approvals-and-sandbox")
            cmd.extend([sid, "-"])

        proc = subprocess.run(
            cmd,
            input=prompt,
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_utf8_env(),
            timeout=max(10, timeout_seconds),
        )

        parsed_sid, fallback_reply = _parse_codex_json_events(proc.stdout)
        reply = ""
        if out_path.exists():
            reply = out_path.read_text(encoding="utf-8", errors="replace").strip()
        if not reply:
            reply = fallback_reply

        stderr_tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        return {
            "ok": proc.returncode == 0,
            "session_id": parsed_sid or sid,
            "profile": eff_profile,
            "model": eff_model,
            "effort": eff_effort,
            "exit_code": proc.returncode,
            "reply": reply,
            "stderr_tail": stderr_tail,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"codex exec 超时（>{timeout_seconds}s）"}
    finally:
        out_path.unlink(missing_ok=True)


def run_codex_review(
    cwd: str,
    mode: str = "uncommitted",
    base: str = "",
    commit: str = "",
    prompt: str = "",
    model: str = "",
    reasoning_effort: str = "",
    profile: str = "review",
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    work_dir = Path(cwd)
    if not work_dir.is_dir():
        return {"ok": False, "error": f"工作目录不存在：{cwd}"}

    codex_exe = find_codex_exe()
    eff_profile, eff_model, eff_effort = _resolve_model_profile(
        "codex", profile or "review", model, reasoning_effort
    )
    fd, out_name = tempfile.mkstemp(prefix="codex_rev_", suffix=".txt")
    os.close(fd)
    out_path = Path(out_name)

    try:
        cmd = [
            str(codex_exe),
            "exec",
            "review",
            "--ignore-user-config",
            "--skip-git-repo-check",
            "-o",
            str(out_path),
            "--json",
        ]
        if eff_effort:
            cmd.extend(["-c", f'model_reasoning_effort="{eff_effort}"'])
        if eff_model:
            cmd.extend(["-m", eff_model])
        norm_mode = (mode or "uncommitted").strip().lower()
        if norm_mode == "base":
            if not base.strip():
                return {"ok": False, "error": "mode='base' 时必须提供 base 分支名。"}
            cmd.extend(["--base", base.strip()])
        elif norm_mode == "commit":
            if not commit.strip():
                return {"ok": False, "error": "mode='commit' 时必须提供 commit SHA。"}
            cmd.extend(["--commit", commit.strip()])
        else:
            cmd.append("--uncommitted")

        stdin_text = prompt.strip() if prompt.strip() else None
        if stdin_text is not None:
            cmd.append("-")

        proc = subprocess.run(
            cmd,
            input=stdin_text,
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_utf8_env(),
            timeout=max(10, timeout_seconds),
        )

        parsed_sid, fallback_reply = _parse_codex_json_events(proc.stdout)
        reply = ""
        if out_path.exists():
            reply = out_path.read_text(encoding="utf-8", errors="replace").strip()
        if not reply:
            reply = fallback_reply

        stderr_tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        return {
            "ok": proc.returncode == 0,
            "session_id": parsed_sid,
            "profile": eff_profile,
            "model": eff_model,
            "effort": eff_effort,
            "exit_code": proc.returncode,
            "reply": reply,
            "stderr_tail": stderr_tail,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"codex review 超时（>{timeout_seconds}s）"}
    finally:
        out_path.unlink(missing_ok=True)


def run_codex_queue(
    thread: str,
    message: str,
    cwd: str = "",
    resume: bool = True,
    timeout_seconds: int = 30,
) -> dict[str, Any]:
    if not thread.strip() or not message.strip():
        return {"ok": False, "error": "thread 和 message 均不能为空。"}
    codex_exe = find_codex_exe()
    cmd = [
        str(codex_exe),
        "queue",
        "--thread",
        thread.strip(),
        "--message",
        message,
    ]
    if resume:
        cmd.append("--resume")
    if cwd.strip():
        cmd.extend(["-C", cwd.strip()])

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_utf8_env(),
            timeout=max(5, timeout_seconds),
        )
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"codex queue 超时（>{timeout_seconds}s）"}


# ---------------------------------------------------------------------------
# Antigravity CLI Execution Helpers
# ---------------------------------------------------------------------------


def find_agy_exe() -> Path:
    """Locate the installed Antigravity CLI (`agy`) executable dynamically."""
    env_exe = os.environ.get("AGY_EXE", "").strip()
    if env_exe:
        p = Path(env_exe)
        if p.is_file():
            return p

    for name in ("agy", "agy.exe"):
        found = shutil.which(name)
        if found:
            p = Path(found)
            if p.is_file():
                return p

    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        candidates.append(Path(local_app_data) / "agy" / "bin" / "agy.exe")
    candidates.append(Path.home() / ".local" / "bin" / "agy.exe")
    candidates.append(Path.home() / ".agy" / "bin" / "agy.exe")

    for p in candidates:
        if p.is_file():
            return p

    raise RuntimeError(
        "未找到 Antigravity CLI (agy)。请执行 `irm https://antigravity.google/cli/install.ps1 | iex` 安装，或设置环境变量 AGY_EXE。"
    )


def _parse_agy_output(stdout_text: str) -> tuple[str, str]:
    """Extract (conversation_id, reply_text) from `agy --output-format json` stdout."""
    stripped = (stdout_text or "").strip()
    if not stripped:
        return "", ""

    def _extract_obj(obj: Any) -> tuple[str, str] | None:
        if not isinstance(obj, dict):
            return None
        cid = ""
        for key in ("conversation_id", "session_id", "id"):
            val = obj.get(key)
            if isinstance(val, str) and val.strip():
                cid = val.strip()
                break
        reply = ""
        for key in ("response", "reply", "text", "last_agent_message", "message"):
            val = obj.get(key)
            if isinstance(val, str) and val.strip():
                reply = val.strip()
                break
        if cid or reply:
            return cid, reply
        return None

    try:
        parsed = json.loads(stripped)
        extracted = _extract_obj(parsed)
        if extracted is not None:
            return extracted
    except json.JSONDecodeError:
        pass

    for line in reversed(stripped.splitlines()):
        candidate = line.strip()
        if not (candidate.startswith("{") and candidate.endswith("}")):
            continue
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        extracted = _extract_obj(parsed)
        if extracted is not None:
            return extracted

    return "", stripped


def run_agy_exec(
    prompt: str,
    cwd: str,
    conversation_id: str = "",
    mode: str = "plan",
    model: str = "",
    effort: str = "",
    profile: str = "",
    sandbox: bool = True,
    bypass_permissions: bool = False,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    work_dir = Path(cwd)
    if not work_dir.is_dir():
        return {"ok": False, "error": f"工作目录不存在：{cwd}"}

    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return {"ok": False, "error": "prompt 不能为空。"}

    if sys.platform == "win32" and len(clean_prompt) > 26000:
        clean_prompt = _truncate_text(clean_prompt, 26000)

    agy_exe = find_agy_exe()
    norm_mode = (mode or "plan").strip().lower()
    if norm_mode not in ("plan", "accept-edits", "auto"):
        norm_mode = "plan"

    inferred_profile = (
        profile.strip().lower() or ("review" if norm_mode == "plan" else "work")
    )
    eff_profile, eff_model, eff_effort = _resolve_model_profile(
        "agy", inferred_profile, model, effort
    )

    cmd = [
        str(agy_exe),
        f"--print={clean_prompt}",
        "--output-format",
        "json",
        "--mode",
        norm_mode,
        "--disable-slash-commands",
    ]
    if bypass_permissions:
        cmd.append("--dangerously-skip-permissions")
    elif sandbox and norm_mode != "plan":
        cmd.append("--sandbox")
    cid = conversation_id.strip()
    if cid:
        cmd.extend(["--conversation", cid])
    if eff_model:
        cmd.extend(["--model", eff_model])
    if eff_effort:
        cmd.extend(["--effort", eff_effort])

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(work_dir),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_utf8_env(),
            timeout=max(10, timeout_seconds),
        )
        parsed_cid, reply = _parse_agy_output(proc.stdout)
        stderr_tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        return {
            "ok": proc.returncode == 0,
            "conversation_id": parsed_cid or cid,
            "profile": eff_profile,
            "model": eff_model,
            "effort": eff_effort,
            "exit_code": proc.returncode,
            "reply": reply,
            "stderr_tail": stderr_tail,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"agy exec 超时（>{timeout_seconds}s）"}


def _run_git_capture(work_dir: Path, args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(work_dir),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_utf8_env(),
        timeout=30,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def _collect_git_review_context(
    work_dir: Path,
    mode: str,
    base: str,
    commit: str,
    max_diff_chars: int = 18000,
) -> tuple[bool, str]:
    rc_top, _, err_top = _run_git_capture(work_dir, ["rev-parse", "--show-toplevel"])
    if rc_top != 0:
        return False, f"目标目录不是 Git 仓库或 git 不可用：{err_top or work_dir}"

    norm_mode = (mode or "uncommitted").strip().lower()
    sections: list[str] = []

    if norm_mode == "base":
        target_base = base.strip()
        if not target_base:
            return False, "mode='base' 时必须提供 base 分支名。"
        diff_range = f"{target_base}...HEAD"
        rc_stat, out_stat, err_stat = _run_git_capture(
            work_dir, ["diff", "--stat", diff_range]
        )
        if rc_stat != 0:
            return False, f"git diff --stat {diff_range} 失败：{err_stat}"
        rc_diff, out_diff, err_diff = _run_git_capture(work_dir, ["diff", diff_range])
        if rc_diff != 0:
            return False, f"git diff {diff_range} 失败：{err_diff}"
        if not out_stat and not out_diff:
            return False, f"相对基线 {target_base} 没有任何变更。"
        sections.append(f"### 变更统计 (git diff --stat {diff_range})\n{out_stat}")
        sections.append(
            f"### 变更详情 (git diff {diff_range})\n{_truncate_text(out_diff, max_diff_chars)}"
        )

    elif norm_mode == "commit":
        target_commit = commit.strip()
        if not target_commit:
            return False, "mode='commit' 时必须提供 commit SHA。"
        rc_stat, out_stat, err_stat = _run_git_capture(
            work_dir, ["show", "--stat", target_commit]
        )
        if rc_stat != 0:
            return False, f"git show --stat {target_commit} 失败：{err_stat}"
        rc_diff, out_diff, err_diff = _run_git_capture(
            work_dir, ["show", "--format=medium", target_commit]
        )
        if rc_diff != 0:
            return False, f"git show {target_commit} 失败：{err_diff}"
        sections.append(f"### 提交摘要 (git show --stat {target_commit})\n{out_stat}")
        sections.append(
            f"### 提交详情 (git show {target_commit})\n{_truncate_text(out_diff, max_diff_chars)}"
        )

    else:
        _, out_status, _ = _run_git_capture(work_dir, ["status", "--short"])
        rc_head, _, _ = _run_git_capture(work_dir, ["rev-parse", "--verify", "HEAD"])
        if rc_head == 0:
            _, out_stat, _ = _run_git_capture(work_dir, ["diff", "--stat", "HEAD"])
            _, out_diff, _ = _run_git_capture(work_dir, ["diff", "HEAD"])
        else:
            _, out_stat, _ = _run_git_capture(work_dir, ["diff", "--stat"])
            _, diff_unstaged, _ = _run_git_capture(work_dir, ["diff"])
            _, diff_staged, _ = _run_git_capture(work_dir, ["diff", "--cached"])
            out_diff = "\n".join(p for p in (diff_staged, diff_unstaged) if p)

        if not out_status and not out_diff:
            return False, "当前工作区没有未提交的变更。"
        if out_status:
            sections.append(f"### 工作区状态 (git status --short)\n{out_status}")
        if out_stat:
            sections.append(f"### 变更统计\n{out_stat}")
        if out_diff:
            sections.append(
                f"### 变更详情\n{_truncate_text(out_diff, max_diff_chars)}"
            )
        else:
            sections.append(
                "### 说明\n当前仅存在未跟踪新文件（见 git status），如有需要请以只读方式查看对应文件。"
            )

    return True, "\n\n".join(sections)


def run_agy_review(
    cwd: str,
    mode: str = "uncommitted",
    base: str = "",
    commit: str = "",
    prompt: str = "",
    model: str = "",
    effort: str = "",
    profile: str = "review",
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    work_dir = Path(cwd)
    if not work_dir.is_dir():
        return {"ok": False, "error": f"工作目录不存在：{cwd}"}

    ok, context_or_err = _collect_git_review_context(
        work_dir=work_dir,
        mode=mode,
        base=base,
        commit=commit,
    )
    if not ok:
        return {"ok": False, "error": context_or_err}

    review_prompt_parts = [
        "请作为独立只读代码审查员（plan 模式，不要修改任何文件），严格审查以下 Git 变更中的逻辑缺陷、边界漏洞、安全隐患、并发/性能问题及测试缺口。",
        "请按优先级列出发现的问题（标注严重程度、文件与位置、原因及修复建议）；若未发现实质性问题，也请明确说明已检查项及潜在残余风险。",
        "注意：若 diff 因长度被截断，你可在当前工作目录下以只读方式查看相关文件以确认细节。",
        context_or_err,
    ]
    extra = (prompt or "").strip()
    if extra:
        review_prompt_parts.append(f"### 补充审查关注点\n{extra}")

    return run_agy_exec(
        prompt="\n\n".join(review_prompt_parts),
        cwd=cwd,
        mode="plan",
        model=model,
        effort=effort,
        profile=profile or "review",
        timeout_seconds=timeout_seconds,
    )


# ---------------------------------------------------------------------------
# Antigravity Transcript Parsers
# ---------------------------------------------------------------------------


def _clean_agy_user_text(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    text = ADDITIONAL_META_RE.sub("", raw).strip()
    m = USER_REQUEST_RE.search(text)
    if m:
        return m.group(1).strip()
    return text


def _load_full_agy_steps(full_path: Path) -> dict[int, str]:
    steps: dict[int, str] = {}
    if not full_path.is_file():
        return steps
    with full_path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            idx = obj.get("step_index")
            content = obj.get("content")
            if isinstance(idx, int) and isinstance(content, str) and content.strip():
                steps[idx] = content.strip()
    return steps


def _iter_agy_transcripts() -> list[Path]:
    root = _agy_brain_dir()
    if not root.exists():
        return []
    files = [
        p
        for p in root.glob("*/.system_generated/logs/transcript.jsonl")
        if p.is_file()
    ]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files


def _parse_agy_transcript(tp: Path) -> dict[str, Any]:
    conv_id = tp.parents[2].name
    updated_at = (
        datetime.fromtimestamp(tp.stat().st_mtime)
        .astimezone()
        .isoformat(timespec="seconds")
    )
    full_steps_cache: dict[int, str] | None = None
    messages: list[dict[str, str]] = []

    with tp.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue

            entry_type = obj.get("type")
            if entry_type == "USER_INPUT":
                txt = _clean_agy_user_text(obj.get("content"))
                if txt:
                    messages.append(
                        {
                            "role": "user",
                            "text": txt,
                            "timestamp": str(obj.get("created_at", "")),
                        }
                    )
            elif entry_type == "PLANNER_RESPONSE":
                content = obj.get("content")
                truncated = obj.get("truncated_fields") or []
                if "content" in truncated:
                    if full_steps_cache is None:
                        full_steps_cache = _load_full_agy_steps(
                            tp.with_name("transcript_full.jsonl")
                        )
                    step_idx = obj.get("step_index")
                    if isinstance(step_idx, int) and step_idx in full_steps_cache:
                        content = full_steps_cache[step_idx]
                if isinstance(content, str) and content.strip():
                    messages.append(
                        {
                            "role": "assistant",
                            "text": content.strip(),
                            "timestamp": str(obj.get("created_at", "")),
                        }
                    )

    return {
        "conversation_id": conv_id,
        "updated_at": updated_at,
        "messages": messages,
    }


def list_agy_sessions(limit: int = 15) -> dict[str, Any]:
    sessions: list[dict[str, Any]] = []
    for tp in _iter_agy_transcripts()[: max(1, limit)]:
        parsed = _parse_agy_transcript(tp)
        user_msgs = [m["text"] for m in parsed["messages"] if m["role"] == "user"]
        assistant_msgs = [
            m["text"] for m in parsed["messages"] if m["role"] == "assistant"
        ]
        sessions.append(
            {
                "conversation_id": parsed["conversation_id"],
                "updated_at": parsed["updated_at"],
                "message_count": len(parsed["messages"]),
                "preview": _truncate_text(user_msgs[0], 180) if user_msgs else "",
                "last_reply_preview": (
                    _truncate_text(assistant_msgs[-1], 180) if assistant_msgs else ""
                ),
            }
        )
    return {"count": len(sessions), "sessions": sessions}


def read_agy_session(
    conversation_id: str = "latest",
    last_turns: int = 6,
    max_chars_per_msg: int = 4000,
) -> dict[str, Any]:
    files = _iter_agy_transcripts()
    if not files:
        return {"ok": False, "error": "未找到任何 Antigravity 会话记录。"}

    target = (conversation_id or "latest").strip()
    chosen_tp: Path | None = None
    if target == "latest":
        chosen_tp = files[0]
    else:
        target_low = target.lower()
        for tp in files:
            if tp.parents[2].name.lower().startswith(target_low):
                chosen_tp = tp
                break

    if chosen_tp is None:
        return {"ok": False, "error": f"未找到匹配的 Antigravity 会话：{conversation_id}"}

    parsed = _parse_agy_transcript(chosen_tp)
    sliced = _slice_last_turns(parsed["messages"], last_turns)
    formatted = [
        {
            "role": m["role"],
            "timestamp": m["timestamp"],
            "text": _truncate_text(m["text"], max_chars_per_msg),
        }
        for m in sliced
    ]
    return {
        "ok": True,
        "conversation_id": parsed["conversation_id"],
        "updated_at": parsed["updated_at"],
        "total_messages": len(parsed["messages"]),
        "returned_messages": len(formatted),
        "messages": formatted,
    }


# ---------------------------------------------------------------------------
# FastMCP Server Factory
# ---------------------------------------------------------------------------


def build_server(role: str = "all") -> FastMCP:
    """Create a FastMCP instance exposing tools appropriate for the given role."""
    norm_role = role.strip().lower()
    if norm_role not in ("antigravity", "codex", "all"):
        raise ValueError(f"Unsupported role: {role}")

    default_agent = "gemini" if norm_role == "antigravity" else (
        "codex" if norm_role == "codex" else "unknown"
    )
    server = FastMCP("codex-collab", log_level="WARNING")

    # Shared board tools (all roles)
    @server.tool()
    def collab_post(
        body: str,
        title: str = "",
        kind: str = "note",
        channel: str = "",
        from_agent: str = "",
        repo_path: str = "",
    ) -> dict[str, Any]:
        """向双端共享协作白板发布消息（省略 channel 时自动按 repo_path 项目名归类）。"""
        return board_post(
            body=body,
            title=title,
            kind=kind,
            channel=channel,
            from_agent=from_agent,
            repo_path=repo_path,
            default_agent=default_agent,
        )

    @server.tool()
    def collab_read(
        channel: str = "",
        kind: str = "",
        limit: int = 5,
        max_chars_per_item: int = 8000,
        repo_path: str = "",
    ) -> dict[str, Any]:
        """读取共享白板：默认按 repo_path 匹配当前项目，未传或未命中时自动返回全局最新条目。"""
        return board_read(
            channel=channel,
            kind=kind,
            limit=limit,
            max_chars_per_item=max_chars_per_item,
            repo_path=repo_path,
        )

    @server.tool()
    def collab_list_channels() -> dict[str, Any]:
        """列出当前协作白板的所有频道、条目数量和最新更新时间。"""
        return board_list_channels()

    @server.tool()
    def collab_clear(channel: str = "default", item_id: str = "") -> dict[str, Any]:
        """清理白板：指定 item_id 删除单条，否则清空指定 channel（'*' 清空全部）。"""
        return board_clear(channel=channel, item_id=item_id)

    @server.tool()
    def collab_get_config() -> dict[str, Any]:
        """查看当前生效的模型与思考强度分档配置（codex/agy 各自的 review 与 work 档位）。"""
        return {
            "ok": True,
            "config_path": str(_config_path()),
            "exists": _config_path().is_file(),
            "config": load_model_config(),
        }

    @server.tool()
    def collab_set_config(
        backend: str,
        profile: str,
        model: str | None = None,
        effort: str | None = None,
    ) -> dict[str, Any]:
        """热更新分档模型配置（backend: 'codex'|'agy'，profile: 'review'|'work'；传 '' 清空回退默认，传 None 保持原值；立即生效无需重启）。"""
        return save_model_config(
            backend=backend, profile=profile, model=model, effort=effort
        )

    # Antigravity -> Codex tools (never expose to codex to avoid recursion)
    if norm_role in ("antigravity", "all"):

        @server.tool()
        def codex_list_sessions(
            limit: int = 15, cwd_filter: str = ""
        ) -> dict[str, Any]:
            """列出本机 Codex 桌面端/CLI 最近的会话（支持按项目路径 cwd_filter 筛选）。"""
            return list_codex_sessions(limit=limit, cwd_filter=cwd_filter)

        @server.tool()
        def codex_read_session(
            session_id: str = "latest",
            last_turns: int = 6,
            max_chars_per_msg: int = 4000,
            include_commentary: bool = False,
        ) -> dict[str, Any]:
            """读取 Codex 会话精华对话（剥离工具调用与系统注入噪音，支持 'latest' 或 ID 前缀）。"""
            return read_codex_session(
                session_id=session_id,
                last_turns=last_turns,
                max_chars_per_msg=max_chars_per_msg,
                include_commentary=include_commentary,
            )

        @server.tool()
        def codex_exec(
            prompt: str,
            cwd: str,
            session_id: str = "",
            reasoning_effort: str = "",
            model: str = "",
            profile: str = "",
            sandbox: str = "workspace-write",
            bypass_sandbox: bool = False,
            ephemeral: bool = False,
            timeout_seconds: int = 300,
        ) -> dict[str, Any]:
            """调用本地 Codex 执行任务或讨论（未指定 model/effort 时按 profile 自动取配置：read-only 默认 review 高思考，写代码默认 work 执行档；传 session_id 可续聊）。"""
            return run_codex_exec(
                prompt=prompt,
                cwd=cwd,
                session_id=session_id,
                reasoning_effort=reasoning_effort,
                model=model,
                profile=profile,
                sandbox=sandbox,
                bypass_sandbox=bypass_sandbox,
                ephemeral=ephemeral,
                timeout_seconds=timeout_seconds,
            )

        @server.tool()
        def codex_review(
            cwd: str,
            mode: str = "uncommitted",
            base: str = "",
            commit: str = "",
            prompt: str = "",
            model: str = "",
            reasoning_effort: str = "",
            profile: str = "review",
            timeout_seconds: int = 300,
        ) -> dict[str, Any]:
            """调用 `codex exec review` 对仓库变更进行代码审查（默认使用 review 档高思考模型，支持单次传 model/reasoning_effort 覆盖）。"""
            return run_codex_review(
                cwd=cwd,
                mode=mode,
                base=base,
                commit=commit,
                prompt=prompt,
                model=model,
                reasoning_effort=reasoning_effort,
                profile=profile,
                timeout_seconds=timeout_seconds,
            )

        @server.tool()
        def codex_queue(
            thread: str,
            message: str,
            cwd: str = "",
            resume: bool = True,
            timeout_seconds: int = 30,
        ) -> dict[str, Any]:
            """将消息直接排队投递到用户 Codex 桌面端现有的指定会话中。"""
            return run_codex_queue(
                thread=thread,
                message=message,
                cwd=cwd,
                resume=resume,
                timeout_seconds=timeout_seconds,
            )

    # Codex -> Antigravity tools
    if norm_role in ("codex", "all"):

        @server.tool()
        def agy_list_sessions(limit: int = 15) -> dict[str, Any]:
            """列出本机 Antigravity 最近的对话会话摘要。"""
            return list_agy_sessions(limit=limit)

        @server.tool()
        def agy_read_session(
            conversation_id: str = "latest",
            last_turns: int = 6,
            max_chars_per_msg: int = 4000,
        ) -> dict[str, Any]:
            """读取 Antigravity 对话精华（支持 'latest' 或 conversation_id 前缀，自动补全截断响应）。"""
            return read_agy_session(
                conversation_id=conversation_id,
                last_turns=last_turns,
                max_chars_per_msg=max_chars_per_msg,
            )

        @server.tool()
        def agy_exec(
            prompt: str,
            cwd: str,
            conversation_id: str = "",
            mode: str = "plan",
            model: str = "",
            effort: str = "",
            profile: str = "",
            sandbox: bool = True,
            bypass_permissions: bool = False,
            timeout_seconds: int = 300,
        ) -> dict[str, Any]:
            """无头调用本地 Antigravity CLI (`agy`) 执行任务或只读讨论（未指定 model/effort 时按 profile 自动取配置：plan 默认 review 档，auto 默认 work 档；支持 conversation_id 续聊）。"""
            return run_agy_exec(
                prompt=prompt,
                cwd=cwd,
                conversation_id=conversation_id,
                mode=mode,
                model=model,
                effort=effort,
                profile=profile,
                sandbox=sandbox,
                bypass_permissions=bypass_permissions,
                timeout_seconds=timeout_seconds,
            )

        @server.tool()
        def agy_review(
            cwd: str,
            mode: str = "uncommitted",
            base: str = "",
            commit: str = "",
            prompt: str = "",
            model: str = "",
            effort: str = "",
            profile: str = "review",
            timeout_seconds: int = 300,
        ) -> dict[str, Any]:
            """无头调用本地 Antigravity CLI (`agy`) 对仓库变更进行只读代码审查（默认使用 review 档高思考模型，支持单次传 model/effort 覆盖）。"""
            return run_agy_review(
                cwd=cwd,
                mode=mode,
                base=base,
                commit=commit,
                prompt=prompt,
                model=model,
                effort=effort,
                profile=profile,
                timeout_seconds=timeout_seconds,
            )

    return server


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Antigravity <-> Codex bidirectional collaboration MCP server"
    )
    parser.add_argument(
        "--role",
        choices=["antigravity", "codex", "all"],
        default="all",
        help="Tool role profile to expose",
    )
    args = parser.parse_args()
    server = build_server(role=args.role)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
