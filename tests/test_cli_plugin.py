"""Seam 2 tests: Public CLI interface for nlm-agy plugin install and bundle validity."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nlm_agy.cli.app import create_cli_app
from nlm_agy.domain.fakes import FakeNotebookAdapter
from nlm_agy.services.context import AppContext
from nlm_agy.storage.profiles import ProfileStore

runner = CliRunner()

ALLOWED_PLUGIN_JSON_FIELDS = {
    "name",
    "description",
    "logo",
    "suggestedPrompts",
    "displayName",
    "version",
    "author",
    "homepage",
    "repository",
    "disabled",
}


def _build_test_app(tmp_path: Path) -> object:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy-config")

    def context_factory(profile: str | None) -> AppContext:
        return AppContext(
            profile_store=store,
            adapter=FakeNotebookAdapter(),
            default_profile=profile,
        )

    return create_cli_app(context_factory=context_factory)


def test_cli_plugin_install_creates_valid_bundle_and_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))
    app = _build_test_app(tmp_path)

    # First install
    first = runner.invoke(app, ["plugin", "install"])  # type: ignore[arg-type]
    assert first.exit_code == 0, first.stdout + first.stderr
    assert "installed" in first.stdout.lower()

    installed_dir = plugins_dir / "nlm-agy"
    assert installed_dir.is_dir()

    # Validate plugin.json schema
    manifest_path = installed_dir / "plugin.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["name"] == "nlm-agy"
    assert set(manifest.keys()).issubset(ALLOWED_PLUGIN_JSON_FIELDS)
    assert isinstance(manifest.get("description"), str) and manifest["description"]

    # Validate mcp_config.json
    mcp_path = installed_dir / "mcp_config.json"
    assert mcp_path.is_file()
    mcp_cfg = json.loads(mcp_path.read_text(encoding="utf-8"))
    assert "nlm-agy" in mcp_cfg["mcpServers"]
    server_cfg = mcp_cfg["mcpServers"]["nlm-agy"]
    cmd_path = Path(server_cfg["command"])
    assert cmd_path.name == "nlm-agy"
    if cmd_path.is_absolute():
        assert cmd_path.is_file()
    assert server_cfg["args"] == ["serve"]

    # Validate rules/AGENTS.md
    rules_path = installed_dir / "rules" / "AGENTS.md"
    assert rules_path.is_file()
    rules_text = rules_path.read_text(encoding="utf-8")
    assert not rules_text.startswith("---")
    assert "nlm-agy login" in rules_text

    # Validate skills/notebooklm/SKILL.md
    skill_path = installed_dir / "skills" / "notebooklm" / "SKILL.md"
    assert skill_path.is_file()
    skill_text = skill_path.read_text(encoding="utf-8")
    assert "language" in skill_text
    assert "artifact_status" in skill_text
    assert "nlm-agy login" in skill_text

    # Idempotent re-run
    second = runner.invoke(app, ["plugin", "install"])  # type: ignore[arg-type]
    assert second.exit_code == 0, second.stdout + second.stderr
    assert "nlm-agy" in second.stdout
    assert manifest_path.is_file()


def test_cli_plugin_install_symlink_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))
    app = _build_test_app(tmp_path)

    first = runner.invoke(app, ["plugin", "install", "--symlink"])  # type: ignore[arg-type]
    assert first.exit_code == 0, first.stdout + first.stderr
    installed_dir = plugins_dir / "nlm-agy"
    assert installed_dir.is_symlink()
    assert (installed_dir / "plugin.json").is_file()

    second = runner.invoke(app, ["plugin", "install", "--symlink"])  # type: ignore[arg-type]
    assert second.exit_code == 0, second.stdout + second.stderr
    assert installed_dir.is_symlink()
