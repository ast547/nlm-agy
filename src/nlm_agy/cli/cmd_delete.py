"""Human-only CLI `delete` commands for Notebooks and Sources."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

import typer

from nlm_agy.cli.state import get_app_context
from nlm_agy.domain.errors import DomainError
from nlm_agy.domain.models import Session


def _run_guarded_delete(
    ctx: typer.Context,
    *,
    profile: str | None,
    yes: bool,
    prompt_text: str,
    action: Callable[[Session], Coroutine[Any, Any, None]],
    success_message: str,
) -> None:
    """Confirm destructive intent, load active Session, run delete, and format errors."""
    app_ctx = get_app_context(ctx, profile_override=profile)
    try:
        profile_name = app_ctx.resolve_profile()
    except ValueError as exc:
        typer.echo(f"Error [VALIDATION_ERROR]: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if not yes:
        typer.confirm(f"{prompt_text} (profile '{profile_name}')?", default=False, abort=True)

    try:
        session = app_ctx.load_active_session(profile_name)
        asyncio.run(action(session))
    except DomainError as exc:
        typer.echo(f"Error [{exc.code}]: {exc.message}", err=True)
        if exc.remediation:
            typer.echo(f"Action: {exc.remediation}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(success_message)


def register_delete_command(app: typer.Typer) -> None:
    """Register the human-only `nlm-agy delete` command group."""
    delete_app = typer.Typer(
        name="delete",
        help="Human-only destructive commands for deleting Notebooks or Sources.",
        no_args_is_help=True,
    )

    @delete_app.command("notebook")
    def delete_notebook_cmd(
        ctx: typer.Context,
        notebook_id: str = typer.Argument(..., help="ID of the Notebook to delete."),
        profile: str | None = typer.Option(
            None,
            "--profile",
            "-p",
            help="Profile name (overrides NLM_AGY_PROFILE).",
        ),
        yes: bool = typer.Option(
            False,
            "--yes",
            "-y",
            help="Skip interactive confirmation prompt.",
        ),
    ) -> None:
        """Delete a Notebook permanently (human-only CLI operation)."""
        app_ctx = get_app_context(ctx, profile_override=profile)

        async def _delete(session: Session) -> None:
            await app_ctx.adapter.delete_notebook(session, notebook_id)

        _run_guarded_delete(
            ctx,
            profile=profile,
            yes=yes,
            prompt_text=f"Delete Notebook '{notebook_id}'",
            action=_delete,
            success_message=f"Deleted Notebook '{notebook_id}'.",
        )

    @delete_app.command("source")
    def delete_source_cmd(
        ctx: typer.Context,
        notebook_id: str = typer.Argument(..., help="ID of the parent Notebook."),
        source_id: str = typer.Argument(..., help="ID of the Source to delete."),
        profile: str | None = typer.Option(
            None,
            "--profile",
            "-p",
            help="Profile name (overrides NLM_AGY_PROFILE).",
        ),
        yes: bool = typer.Option(
            False,
            "--yes",
            "-y",
            help="Skip interactive confirmation prompt.",
        ),
    ) -> None:
        """Delete a Source from a Notebook permanently (human-only CLI operation)."""
        app_ctx = get_app_context(ctx, profile_override=profile)

        async def _delete(session: Session) -> None:
            await app_ctx.adapter.delete_source(session, notebook_id, source_id)

        _run_guarded_delete(
            ctx,
            profile=profile,
            yes=yes,
            prompt_text=f"Delete Source '{source_id}' from Notebook '{notebook_id}'",
            action=_delete,
            success_message=f"Deleted Source '{source_id}' from Notebook '{notebook_id}'.",
        )

    app.add_typer(delete_app, name="delete")
