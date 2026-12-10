"""Antigravity plugin bundle discovery and idempotent installation service."""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PLUGIN_NAME = "nlm-agy"


@dataclass(slots=True, frozen=True)
class PluginInstallResult:
    """Outcome of installing the nlm-agy Antigravity plugin bundle."""

    target_dir: Path
    status: Literal["installed", "updated"]
    method: Literal["copy", "symlink"]


def resolve_plugins_dir(plugins_dir: Path | None = None) -> Path:
    """Resolve the global Antigravity plugins directory."""
    if plugins_dir is not None:
        return plugins_dir.expanduser()
    override = os.environ.get("NLM_AGY_PLUGINS_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".gemini" / "config" / "plugins"


def resolve_mcp_command() -> str:
    """Resolve the absolute path to the nlm-agy executable when available."""
    sibling = Path(sys.executable).parent / PLUGIN_NAME
    if sibling.is_file():
        return str(sibling)
    found = shutil.which(PLUGIN_NAME)
    if found:
        return found
    return PLUGIN_NAME


def get_bundle_dir() -> Path:
    """Return the path to the packaged nlm-agy Antigravity plugin bundle."""
    bundle = Path(__file__).resolve().parent.parent / "plugin_bundle"
    if not bundle.is_dir():
        raise FileNotFoundError(f"Packaged plugin bundle not found at {bundle}")
    return bundle


def install_plugin(
    plugins_dir: Path | None = None,
    *,
    symlink: bool = False,
) -> PluginInstallResult:
    """Idempotently install or link the nlm-agy plugin bundle into Antigravity's plugins dir."""
    root = resolve_plugins_dir(plugins_dir)
    root.mkdir(parents=True, exist_ok=True)
    target = root / PLUGIN_NAME
    bundle = get_bundle_dir()

    existed = target.exists() or target.is_symlink()

    if symlink:
        if target.is_symlink() and target.resolve() == bundle.resolve():
            return PluginInstallResult(target_dir=target, status="updated", method="symlink")
        _remove_existing_target(target)
        target.symlink_to(bundle, target_is_directory=True)
        return PluginInstallResult(
            target_dir=target,
            status="updated" if existed else "installed",
            method="symlink",
        )

    _remove_existing_target(target)
    shutil.copytree(bundle, target)
    mcp_path = target / "mcp_config.json"
    mcp_cfg = json.loads(mcp_path.read_text(encoding="utf-8"))
    if isinstance(mcp_cfg, dict):
        servers = mcp_cfg.get("mcpServers")
        if isinstance(servers, dict) and isinstance(servers.get(PLUGIN_NAME), dict):
            servers[PLUGIN_NAME]["command"] = resolve_mcp_command()
            mcp_path.write_text(json.dumps(mcp_cfg, indent=2) + "\n", encoding="utf-8")
    return PluginInstallResult(
        target_dir=target,
        status="updated" if existed else "installed",
        method="copy",
    )


def _load_plugin_json(
    path: Path,
    remediation: str,
) -> tuple[dict[str, object] | None, tuple[bool, str, str | None] | None]:
    if not path.is_file():
        return None, (False, f"Missing {path.name} at {path}.", remediation)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, (False, f"Invalid {path.name} at {path}: {exc}", remediation)
    if not isinstance(data, dict):
        return None, (False, f"Invalid {path.name} at {path}: expected JSON object.", remediation)
    return data, None


def inspect_installed_plugin(plugins_dir: Path | None = None) -> tuple[bool, str, str | None]:
    """Check whether the nlm-agy Antigravity plugin is properly installed."""
    target = resolve_plugins_dir(plugins_dir) / PLUGIN_NAME
    remediation = "Run `nlm-agy plugin install`."

    if not target.exists():
        return False, f"Plugin directory not found at {target}.", remediation

    manifest_path = target / "plugin.json"
    manifest, err = _load_plugin_json(manifest_path, remediation)
    if err is not None:
        return err
    assert manifest is not None
    if manifest.get("name") != PLUGIN_NAME:
        return False, f"Unexpected plugin manifest name in {manifest_path}.", remediation

    mcp_path = target / "mcp_config.json"
    mcp_cfg, err = _load_plugin_json(mcp_path, remediation)
    if err is not None:
        return err
    assert mcp_cfg is not None
    servers = mcp_cfg.get("mcpServers")
    if not isinstance(servers, dict) or PLUGIN_NAME not in servers:
        return False, f"Missing '{PLUGIN_NAME}' MCP server entry in {mcp_path}.", remediation

    return True, f"Plugin '{PLUGIN_NAME}' installed at {target}.", None


def _remove_existing_target(target: Path) -> None:
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)
