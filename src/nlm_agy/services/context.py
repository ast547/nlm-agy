"""Shared application context for MCP and CLI layers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from nlm_agy.domain.adapter import BrowserLoginAdapter, NotebookAdapter
from nlm_agy.domain.models import Session
from nlm_agy.storage.profiles import ProfileStore

BrowserChecker = Callable[[], tuple[bool, str, str | None]]


@dataclass(slots=True)
class AppContext:
    """Dependency container holding ProfileStore, NotebookAdapter, and active profile override."""

    profile_store: ProfileStore
    adapter: NotebookAdapter
    default_profile: str | None = None
    workspace_dir: Path | None = None
    browser_login: BrowserLoginAdapter | None = None
    browser_checker: BrowserChecker | None = None

    def resolve_profile(self, profile: str | None = None) -> str:
        """Resolve active Profile: explicit override -> default_profile -> env -> 'default'."""
        return self.profile_store.resolve_profile_name(profile or self.default_profile)

    def load_active_session(self, profile: str | None = None) -> Session:
        """Load the persisted Session for the resolved Profile."""
        name = self.resolve_profile(profile)
        return self.profile_store.load_session(name)
