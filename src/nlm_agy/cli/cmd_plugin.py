"""CLI `plugin` subcommands for managing the nlm-agy Antigravity plugin."""

from __future__ import annotations

import typer

from nlm_agy.services.plugin import install_plugin


def register_plugin_command(app: typer.Typer) -> None:
    """Register the `nlm-agy plugin` command group."""
    plugin_app = typer.Typer(
        name="plugin",
        help="Manage the nlm-agy Antigravity plugin bundle.",
        no_args_is_help=True,
    )

    @plugin_app.command("install")
    def install_cmd(
        symlink: bool = typer.Option(
            False,
            "--symlink",
            help="Symlink the packaged plugin bundle instead of copying files.",
        ),
    ) -> None:
        """Idempotently install the nlm-agy plugin into Antigravity's plugins directory."""
        result = install_plugin(symlink=symlink)
        if result.status == "installed":
            typer.echo(f"Installed nlm-agy plugin ({result.method}) to {result.target_dir}")
        else:
            typer.echo(
                f"nlm-agy plugin is already installed at {result.target_dir} "
                f"({result.method}, updated)."
            )

    app.add_typer(plugin_app, name="plugin")
