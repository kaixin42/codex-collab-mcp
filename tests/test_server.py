"""End-to-end verification tests for codex-collab-mcp."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_DIR = Path(__file__).resolve().parents[1]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import server  # noqa: E402

EXPECTED_AGY_TOOLS = {
    "collab_post",
    "collab_read",
    "collab_list_channels",
    "collab_clear",
    "collab_get_config",
    "collab_set_config",
    "codex_list_sessions",
    "codex_read_session",
    "codex_exec",
    "codex_review",
    "codex_queue",
}

EXPECTED_CODEX_TOOLS = {
    "collab_post",
    "collab_read",
    "collab_list_channels",
    "collab_clear",
    "collab_get_config",
    "collab_set_config",
    "agy_list_sessions",
    "agy_read_session",
    "agy_exec",
    "agy_review",
}


def test_find_codex_exe() -> None:
    exe = server.find_codex_exe()
    assert exe.is_file(), f"codex.exe not found: {exe}"
    print(f"[PASS] find_codex_exe -> {exe}")


def test_find_agy_exe() -> None:
    exe = server.find_agy_exe()
    assert exe.is_file(), f"agy.exe not found: {exe}"
    print(f"[PASS] find_agy_exe -> {exe}")


def test_parse_agy_output() -> None:
    cid, reply = server._parse_agy_output(
        '{"conversation_id":"abc-123","status":"SUCCESS","response":"OK\\n"}'
    )
    assert cid == "abc-123" and reply == "OK", (cid, reply)

    cid2, reply2 = server._parse_agy_output(
        'Fetching info...\n{"conversation_id":"def-456","response":"Done"}'
    )
    assert cid2 == "def-456" and reply2 == "Done", (cid2, reply2)

    cid3, reply3 = server._parse_agy_output("plain text response")
    assert cid3 == "" and reply3 == "plain text response", (cid3, reply3)
    print("[PASS] parse_agy_output")


def test_role_tool_isolation() -> None:
    async def _check() -> None:
        agy_srv = server.build_server("antigravity")
        agy_tools = {t.name for t in await agy_srv.list_tools()}
        assert agy_tools == EXPECTED_AGY_TOOLS, f"AGY mismatch: {agy_tools}"

        codex_srv = server.build_server("codex")
        codex_tools = {t.name for t in await codex_srv.list_tools()}
        assert codex_tools == EXPECTED_CODEX_TOOLS, f"Codex mismatch: {codex_tools}"

    asyncio.run(_check())
    print("[PASS] role_tool_isolation (antigravity=11 tools, codex=10 tools)")


def test_model_config_profiles() -> None:
    old_cfg = os.environ.get("AI_COLLAB_CONFIG")
    with tempfile.TemporaryDirectory(prefix="collab_cfg_") as tmp_dir:
        cfg_file = Path(tmp_dir) / "config.json"
        os.environ["AI_COLLAB_CONFIG"] = str(cfg_file)
        try:
            default_cfg = server.load_model_config()
            assert default_cfg["codex"]["review"]["effort"] == "high"
            assert default_cfg["codex"]["work"]["effort"] == "medium"

            saved = server.save_model_config(
                backend="codex",
                profile="review",
                model="gpt-test-review",
                effort="max",
            )
            assert saved["ok"] is True and cfg_file.is_file()

            prof, mdl, eff = server._resolve_model_profile("codex", "review", "", "")
            assert (prof, mdl, eff) == ("review", "gpt-test-review", "max")

            prof2, mdl2, eff2 = server._resolve_model_profile(
                "codex", "review", "override-model", "low"
            )
            assert (prof2, mdl2, eff2) == ("review", "override-model", "low")

            bad = server.save_model_config("invalid", "review", model="x")
            assert bad["ok"] is False
        finally:
            if old_cfg is None:
                os.environ.pop("AI_COLLAB_CONFIG", None)
            else:
                os.environ["AI_COLLAB_CONFIG"] = old_cfg
    print("[PASS] model_config_profiles")


def test_board_crud_isolated() -> None:
    old_env = os.environ.get("AI_COLLAB_DATA_DIR")
    with tempfile.TemporaryDirectory(prefix="collab_test_") as tmp_dir:
        os.environ["AI_COLLAB_DATA_DIR"] = tmp_dir
        try:
            r1 = server.board_post(
                body="设计文档内容",
                title="Auth Spec",
                kind="spec",
                channel="proj-a",
                default_agent="gemini",
                repo_path="C:/Work/demo",
            )
            assert r1["ok"] is True
            r2 = server.board_post(
                body="执行完成",
                title="Auth Result",
                kind="result",
                channel="proj-a",
                default_agent="codex",
            )
            assert r2["ok"] is True
            r3 = server.board_post(
                body="另一个频道",
                title="Other",
                kind="note",
                channel="proj-b",
                default_agent="gemini",
            )
            assert r3["ok"] is True

            ch = server.board_list_channels()
            assert ch["total_items"] == 3
            assert {c["channel"] for c in ch["channels"]} == {"proj-a", "proj-b"}

            read_a = server.board_read(channel="proj-a", kind="spec", limit=5)
            assert read_a["returned"] == 1
            assert read_a["items"][0]["id"] == r1["id"]
            assert read_a["items"][0]["from_agent"] == "gemini"

            read_trunc = server.board_read(
                channel="proj-a", limit=5, max_chars_per_item=2
            )
            assert "已截断" in read_trunc["items"][0]["body"]

            del_one = server.board_clear(item_id=r1["id"])
            assert del_one["removed"] == 1
            del_ch = server.board_clear(channel="proj-a")
            assert del_ch["removed"] == 1
            assert del_ch["remaining"] == 1

            del_all = server.board_clear(channel="*")
            assert del_all["remaining"] == 0

            # Auto-channel inference & repo_path fallback tests
            auto_p = server.board_post(
                body="按路径自动归类",
                title="Auto Spec",
                kind="spec",
                repo_path="C:\\Work\\Demo-Repo\\",
                default_agent="gemini",
            )
            assert auto_p["channel"] == "Demo-Repo"

            other_p = server.board_post(
                body="全局最新一条",
                title="Latest Note",
                kind="note",
                repo_path="C:/Work/Other-Repo",
                default_agent="codex",
            )
            assert other_p["channel"] == "Other-Repo"

            hit_repo = server.board_read(repo_path="c:/work/demo-repo")
            assert hit_repo["matched_by"] == "repo_path"
            assert hit_repo["returned"] == 1
            assert hit_repo["items"][0]["id"] == auto_p["id"]

            miss_repo = server.board_read(repo_path="C:/Work/nonexistent", limit=1)
            assert miss_repo["matched_by"] == "latest_fallback"
            assert miss_repo["returned"] == 1
            assert miss_repo["items"][0]["id"] == other_p["id"]

            server.board_clear(channel="*")
        finally:
            if old_env is None:
                os.environ.pop("AI_COLLAB_DATA_DIR", None)
            else:
                os.environ["AI_COLLAB_DATA_DIR"] = old_env
    print("[PASS] board_crud_isolated")


def test_real_session_readers() -> None:
    codex_list = server.list_codex_sessions(limit=3)
    assert codex_list["count"] > 0, "Expected at least 1 local Codex session"
    codex_latest = server.read_codex_session(session_id="latest", last_turns=2)
    assert codex_latest["ok"] is True and codex_latest["returned_messages"] > 0
    for msg in codex_latest["messages"]:
        assert not msg["text"].startswith("# AGENTS.md")
        assert not msg["text"].startswith("<environment_context>")

    agy_list = server.list_agy_sessions(limit=3)
    assert agy_list["count"] > 0, "Expected at least 1 local AGY session"
    agy_latest = server.read_agy_session(conversation_id="latest", last_turns=2)
    assert agy_latest["ok"] is True and agy_latest["returned_messages"] > 0
    for msg in agy_latest["messages"]:
        assert "<ADDITIONAL_METADATA>" not in msg["text"]

    print(
        f"[PASS] real_session_readers (codex={codex_list['count']}, agy={agy_list['count']})"
    )


def test_stdio_mcp_handshake() -> None:
    async def _handshake(role: str, expected: set[str]) -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(PROJECT_DIR / "server.py"), "--role", role],
            env=server._utf8_env(),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init_res = await session.initialize()
                assert init_res.serverInfo.name == "codex-collab"
                tools_res = await session.list_tools()
                names = {t.name for t in tools_res.tools}
                assert names == expected, f"{role} stdio tools mismatch: {names}"

    asyncio.run(_handshake("antigravity", EXPECTED_AGY_TOOLS))
    asyncio.run(_handshake("codex", EXPECTED_CODEX_TOOLS))
    print("[PASS] stdio_mcp_handshake (both roles)")


def test_codex_exec_smoke() -> None:
    res = server.run_codex_exec(
        prompt="Reply with exactly: OK",
        cwd=str(PROJECT_DIR),
        reasoning_effort="low",
        sandbox="read-only",
        ephemeral=True,
        timeout_seconds=120,
    )
    assert res["ok"] is True, f"codex_exec failed: {res}"
    assert "OK" in res["reply"], f"Unexpected reply: {res}"
    assert res["profile"] == "review" and res["effort"] == "low"
    print(
        f"[PASS] codex_exec_smoke (session_id={res['session_id']}, model={res['model']!r}, effort={res['effort']!r})"
    )


def test_collect_git_review_context() -> None:
    ok, ctx = server._collect_git_review_context(
        work_dir=PROJECT_DIR,
        mode="commit",
        base="",
        commit="HEAD",
        max_diff_chars=2000,
    )
    assert ok is True, f"commit context failed: {ctx}"
    assert "提交摘要" in ctx and "提交详情" in ctx, ctx
    print("[PASS] collect_git_review_context")


def test_agy_exec_smoke() -> None:
    res = server.run_agy_exec(
        prompt="Reply with exactly: OK",
        cwd=str(PROJECT_DIR),
        mode="plan",
        timeout_seconds=120,
    )
    assert res["ok"] is True, f"agy_exec (plan) failed: {res}"
    assert "OK" in res["reply"], f"Unexpected agy reply (plan): {res}"
    assert res["profile"] == "review"

    res_auto = server.run_agy_exec(
        prompt="Do not modify any files or run any commands. Reply with exactly: OK",
        cwd=str(PROJECT_DIR),
        mode="auto",
        sandbox=True,
        timeout_seconds=120,
    )
    assert res_auto["ok"] is True, f"agy_exec (auto+sandbox) failed: {res_auto}"
    assert "OK" in res_auto["reply"], f"Unexpected agy reply (auto+sandbox): {res_auto}"
    assert res_auto["profile"] == "work"
    print(
        f"[PASS] agy_exec_smoke (review_model={res['model']!r}, work_model={res_auto['model']!r})"
    )


def main() -> None:
    test_find_codex_exe()
    test_find_agy_exe()
    test_parse_agy_output()
    test_model_config_profiles()
    test_role_tool_isolation()
    test_board_crud_isolated()
    test_real_session_readers()
    test_collect_git_review_context()
    test_stdio_mcp_handshake()
    test_codex_exec_smoke()
    test_agy_exec_smoke()
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    main()
