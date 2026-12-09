"""Non-destructive diagnostic service for nlm-agy doctor."""

from __future__ import annotations

import stat
from dataclasses import dataclass
from pathlib import Path

from nlm_agy.domain.errors import DomainError, SessionMissingError
from nlm_agy.services.context import AppContext
from nlm_agy.services.plugin import inspect_installed_plugin


@dataclass(slots=True, frozen=True)
class DoctorCheck:
    """Result of a single non-destructive diagnostic check."""

    name: str
    passed: bool
    message: str
    remediation: str | None = None


@dataclass(slots=True, frozen=True)
class DoctorReport:
    """Aggregated diagnostic report for nlm-agy doctor."""

    profile: str
    checks: list[DoctorCheck]

    @property
    def all_passed(self) -> bool:
        """Return True only when every critical check passed."""
        return all(check.passed for check in self.checks)


class DoctorService:
    """Runs four non-destructive health checks for nlm-agy."""

    def __init__(self, ctx: AppContext) -> None:
        self.ctx = ctx

    async def run(self, profile: str | None = None) -> DoctorReport:
        """Execute all four diagnostic checks and return a structured report."""
        profile_name = self.ctx.resolve_profile(profile)
        checks = [
            self._check_session_file(profile_name),
            await self._check_connectivity(profile_name),
            self._check_playwright_browser(),
            self._check_plugin(),
        ]
        return DoctorReport(profile=profile_name, checks=checks)

    def _check_session_file(self, profile_name: str) -> DoctorCheck:
        sfile = self.ctx.profile_store.session_file_path(profile_name)
        if not sfile.is_file():
            return DoctorCheck(
                name="Session file & permissions",
                passed=False,
                message=f"Session file missing at {sfile}.",
                remediation=f"Run `nlm-agy login --profile {profile_name}`.",
            )

        mode = stat.S_IMODE(sfile.stat().st_mode)
        if mode != 0o600:
            return DoctorCheck(
                name="Session file & permissions",
                passed=False,
                message=(
                    f"Session file {sfile} has overly permissive mode {oct(mode)}; "
                    "expected 0o600."
                ),
                remediation=f"Run `chmod 600 {sfile}`.",
            )

        return DoctorCheck(
            name="Session file & permissions",
            passed=True,
            message=f"Session file exists at {sfile} with 0600 permissions.",
        )

    async def _check_connectivity(self, profile_name: str) -> DoctorCheck:
        try:
            session = self.ctx.profile_store.load_session(profile_name)
        except SessionMissingError as exc:
            return DoctorCheck(
                name="NotebookLM connectivity",
                passed=False,
                message=f"Skipped: {exc.message}",
                remediation=exc.remediation,
            )

        try:
            notebooks = await self.ctx.adapter.list_notebooks(session)
        except DomainError as exc:
            return DoctorCheck(
                name="NotebookLM connectivity",
                passed=False,
                message=exc.message,
                remediation=exc.remediation or f"Run `nlm-agy login --profile {profile_name}`.",
            )

        return DoctorCheck(
            name="NotebookLM connectivity",
            passed=True,
            message=f"Connected to NotebookLM ({len(notebooks)} notebook(s) visible).",
        )

    def _check_playwright_browser(self) -> DoctorCheck:
        checker = self.ctx.browser_checker or _default_playwright_check
        passed, message, remediation = checker()
        return DoctorCheck(
            name="Playwright browser",
            passed=passed,
            message=message,
            remediation=remediation,
        )

    def _check_plugin(self) -> DoctorCheck:
        passed, message, remediation = inspect_installed_plugin()
        return DoctorCheck(
            name="Antigravity plugin",
            passed=passed,
            message=message,
            remediation=remediation,
        )


def _default_playwright_check() -> tuple[bool, str, str | None]:
    """Verify Playwright and its Chromium binary are available without launching a browser."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return (
            False,
            "Playwright package is not installed.",
            "Run `uv sync` and `uv run playwright install chromium`.",
        )

    try:
        with sync_playwright() as pw:
            exe = Path(pw.chromium.executable_path)
            if exe.is_file():
                return True, f"Playwright Chromium available at {exe}.", None
            return (
                False,
                f"Playwright Chromium binary not found at {exe}.",
                "Run `uv run playwright install chromium`.",
            )
    except Exception as exc:
        return (
            False,
            f"Unable to verify Playwright Chromium availability: {exc}",
            "Run `uv run playwright install chromium`.",
        )
