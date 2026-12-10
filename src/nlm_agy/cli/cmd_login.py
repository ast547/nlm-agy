"""CLI `login` command registration."""

from __future__ import annotations

import asyncio
import shutil

import typer

from nlm_agy.cli.state import get_app_context
from nlm_agy.domain.errors import DomainError
from nlm_agy.domain.models import Session
from nlm_agy.storage.browser_login import PlaywrightBrowserLoginAdapter


def register_login_command(app: typer.Typer) -> None:
    """Register the `nlm-agy login` command."""

    @app.command("login")
    def login_cmd(
        ctx: typer.Context,
        profile: str | None = typer.Option(
            None,
            "--profile",
            "-p",
            help="Profile name to authenticate (overrides NLM_AGY_PROFILE).",
        ),
        browser: str = typer.Option(
            "auto",
            "--browser",
            help="Browser channel to launch: auto, chrome, or chromium.",
        ),
        fresh: bool = typer.Option(
            False,
            "--fresh",
            help="Clear the isolated browser profile directory before logging in.",
        ),
    ) -> None:
        """Authenticate with Google NotebookLM in an isolated Playwright browser."""
        app_ctx = get_app_context(ctx, profile_override=profile)
        try:
            profile_name = app_ctx.resolve_profile()
            if fresh:
                existing_browser_dir = app_ctx.profile_store.browser_profile_dir(profile_name)
                if existing_browser_dir.exists():
                    shutil.rmtree(existing_browser_dir)
            browser_dir = app_ctx.profile_store.ensure_browser_profile_dir(profile_name)
            login_adapter = app_ctx.browser_login or PlaywrightBrowserLoginAdapter(browser=browser)
            storage_state = asyncio.run(login_adapter.login(profile_name, browser_dir))
            session_path = app_ctx.profile_store.save_session(
                Session(profile=profile_name, storage_state=storage_state)
            )
        except DomainError as exc:
            typer.echo(f"Error [{exc.code}]: {exc.message}", err=True)
            if exc.remediation:
                typer.echo(f"Action: {exc.remediation}", err=True)
            raise typer.Exit(code=1) from exc
        except ValueError as exc:
            typer.echo(f"Error [VALIDATION_ERROR]: {exc}", err=True)
            raise typer.Exit(code=1) from exc

        typer.echo(f"Logged in to profile '{profile_name}'.")
        typer.echo(f"Session saved to {session_path}")
