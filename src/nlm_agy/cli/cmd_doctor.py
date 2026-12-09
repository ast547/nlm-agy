"""CLI `doctor` command registration for non-destructive diagnostics."""

from __future__ import annotations

import asyncio

import typer

from nlm_agy.cli.state import get_app_context
from nlm_agy.services.doctor import DoctorService


def register_doctor_command(app: typer.Typer) -> None:
    """Register the `nlm-agy doctor` command."""

    @app.command("doctor")
    def doctor_cmd(
        ctx: typer.Context,
        profile: str | None = typer.Option(
            None,
            "--profile",
            "-p",
            help="Profile name to diagnose (overrides NLM_AGY_PROFILE).",
        ),
    ) -> None:
        """Run non-destructive diagnostics for Session, connectivity, browser, and plugin."""
        app_ctx = get_app_context(ctx, profile_override=profile)
        report = asyncio.run(DoctorService(app_ctx).run())
        typer.echo(f"nlm-agy doctor (profile: {report.profile})")
        for check in report.checks:
            tag = "PASS" if check.passed else "FAIL"
            typer.echo(f"[{tag}] {check.name}: {check.message}")
            if check.remediation:
                typer.echo(f"       Action: {check.remediation}")

        if not report.all_passed:
            raise typer.Exit(code=1)
