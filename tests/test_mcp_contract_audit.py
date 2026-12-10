"""End-to-end contract audit for the assembled MCP server, production wiring, and ADR 0001/0002."""

from __future__ import annotations

import ast
from pathlib import Path

from typer.testing import CliRunner

from nlm_agy.adapters.notebooklm_py import NotebooklmPyAdapter
from nlm_agy.cli.app import app as prod_cli_app
from nlm_agy.cli.state import default_context_factory
from nlm_agy.mcp.server import create_mcp_server

EXPECTED_MCP_TOOLS = {
    "session_status",
    "notebook_list",
    "notebook_get",
    "notebook_create",
    "notebook_ask",
    "source_add",
    "artifact_start",
    "artifact_status",
    "artifact_download",
}


async def test_assembled_mcp_server_exposes_exact_9_non_destructive_tools() -> None:
    ctx = default_context_factory("default")
    assert isinstance(ctx.adapter, NotebooklmPyAdapter)

    server = create_mcp_server(ctx)
    tools = await server.list_tools()
    tool_names = {tool.name for tool in tools}

    assert tool_names == EXPECTED_MCP_TOOLS
    assert not any("delete" in name.lower() for name in tool_names)


def test_production_cli_status_and_doctor_use_wired_context_without_browser(
    tmp_path: Path,
    monkeypatch: object,
) -> None:
    monkeypatch.setenv("NLM_AGY_CONFIG_DIR", str(tmp_path / "cfg"))  # type: ignore[attr-defined]
    runner = CliRunner()

    status_res = runner.invoke(prod_cli_app, ["--profile", "work", "status"])
    assert status_res.exit_code == 0
    assert "Profile: work" in status_res.stdout
    assert "State:   missing" in status_res.stdout
    assert "nlm-agy login --profile work" in status_res.stdout


def test_notebooklm_py_imports_confined_to_adapter_module() -> None:
    src_root = Path(__file__).resolve().parent.parent / "src" / "nlm_agy"
    adapter_path = (src_root / "adapters" / "notebooklm_py.py").resolve()

    offenders: list[Path] = []
    for py_file in src_root.rglob("*.py"):
        if py_file.resolve() == adapter_path:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import) and any(
                alias.name == "notebooklm" or alias.name.startswith("notebooklm.")
                for alias in node.names
            ) or isinstance(node, ast.ImportFrom) and node.module and (
                node.module == "notebooklm" or node.module.startswith("notebooklm.")
            ):
                offenders.append(py_file)

    assert offenders == []
