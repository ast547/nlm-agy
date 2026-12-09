"""Playwright-based isolated interactive browser login adapter."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from nlm_agy.domain.errors import BrowserLoginError

_NOTEBOOKLM_URL = "https://notebooklm.google.com/"
_LOGIN_TIMEOUT_SECONDS = 300


class PlaywrightBrowserLoginAdapter:
    """Runs interactive Google login in an isolated Playwright persistent context."""

    async def login(
        self,
        profile: str,
        browser_profile_dir: Path,
    ) -> dict[str, Any]:
        """Launch Chromium with an isolated user_data_dir and capture storage_state."""
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise BrowserLoginError(
                "Playwright is not available in this environment.",
                remediation="Run `uv sync` and `uv run playwright install chromium`.",
                details={"profile": profile},
            ) from exc

        try:
            async with async_playwright() as pw:
                context = await pw.chromium.launch_persistent_context(
                    user_data_dir=str(browser_profile_dir),
                    headless=False,
                )
                try:
                    page = context.pages[0] if context.pages else await context.new_page()
                    await page.goto(_NOTEBOOKLM_URL, wait_until="domcontentloaded")
                    await self._wait_for_authenticated_page(page)
                    state = await context.storage_state()
                    return dict(state)
                finally:
                    await context.close()
        except BrowserLoginError:
            raise
        except Exception as exc:
            raise BrowserLoginError(
                f"Interactive login failed for profile '{profile}': {exc}",
                remediation=(
                    "Ensure Chromium is installed (`uv run playwright install chromium`) "
                    "and complete Google sign-in in the opened browser window."
                ),
                details={"profile": profile},
            ) from exc

    @staticmethod
    async def _wait_for_authenticated_page(page: Any) -> None:
        """Wait until the browser lands on notebooklm.google.com after Google sign-in."""
        deadline = asyncio.get_running_loop().time() + _LOGIN_TIMEOUT_SECONDS
        while asyncio.get_running_loop().time() < deadline:
            url = getattr(page, "url", "") or ""
            if url.startswith(_NOTEBOOKLM_URL) and "accounts.google.com" not in url:
                return
            await asyncio.sleep(0.5)
        raise BrowserLoginError(
            "Timed out waiting for Google sign-in to complete.",
            remediation="Retry `nlm-agy login` and finish signing in within 5 minutes.",
        )
