"""Shared CLI state and context resolution helpers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import typer

from nlm_agy.adapters.notebooklm_py import NotebooklmPyAdapter
from nlm_agy.services.context import AppContext
from nlm_agy.storage.browser_login import PlaywrightBrowserLoginAdapter
from nlm_agy.storage.profiles import ProfileStore

ContextFactory = Callable[[str | None], AppContext]


def default_context_factory(profile: str | None = None) -> AppContext:
    """Build default AppContext using ProfileStore and the production NotebooklmPyAdapter."""
    return AppContext(
        profile_store=ProfileStore(),
        adapter=NotebooklmPyAdapter(),
        default_profile=profile,
        workspace_dir=Path.cwd(),
        browser_login=PlaywrightBrowserLoginAdapter(),
    )


@dataclass(slots=True)
class CliState:
    """Typer context object holding root CLI options and context factory."""

    profile: str | None
    context_factory: ContextFactory


def get_app_context(typer_ctx: typer.Context, profile_override: str | None = None) -> AppContext:
    """Resolve AppContext from Typer context, honoring subcommand or root --profile."""
    state = typer_ctx.obj
    if not isinstance(state, CliState):
        return default_context_factory(profile_override)
    effective_profile = profile_override or state.profile
    return state.context_factory(effective_profile)
