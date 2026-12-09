"""Root Typer CLI application for nlm-agy."""

from __future__ import annotations

import typer

from nlm_agy.cli.cmd_delete import register_delete_command
from nlm_agy.cli.cmd_doctor import register_doctor_command
from nlm_agy.cli.cmd_login import register_login_command
from nlm_agy.cli.cmd_plugin import register_plugin_command
from nlm_agy.cli.cmd_serve import register_serve_command
from nlm_agy.cli.cmd_status import register_status_command
from nlm_agy.cli.state import CliState, ContextFactory, default_context_factory


def create_cli_app(context_factory: ContextFactory | None = None) -> typer.Typer:
    """Create the `nlm-agy` Typer CLI application with modular subcommands."""
    factory = context_factory or default_context_factory
    cli = typer.Typer(
        name="nlm-agy",
        help="Google NotebookLM CLI & Stdio MCP server for Antigravity.",
        no_args_is_help=True,
    )

    @cli.callback()
    def root_callback(
        ctx: typer.Context,
        profile: str | None = typer.Option(
            None,
            "--profile",
            "-p",
            help="Active Profile name (overrides NLM_AGY_PROFILE).",
        ),
    ) -> None:
        ctx.obj = CliState(profile=profile, context_factory=factory)

    register_status_command(cli)
    register_doctor_command(cli)
    register_login_command(cli)
    register_delete_command(cli)
    register_plugin_command(cli)
    register_serve_command(cli)
    return cli


app = create_cli_app()


def main() -> None:
    """Entry point for the `nlm-agy` console script."""
    app()
