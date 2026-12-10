"""Playwright-based isolated interactive browser login adapter."""

from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from nlm_agy.domain.errors import BrowserLoginError

_NOTEBOOKLM_URL = "https://notebooklm.google.com/"
_ACCEPTED_APP_HOSTS = frozenset({"notebooklm.google.com", "notebook.google.com"})
_AUTH_COOKIE_NAMES = frozenset(
    {"SID", "__Secure-1PSID", "__Secure-3PSID", "SAPISID", "__Secure-1PAPISID"}
)
_SUPPORTED_BROWSERS = frozenset({"auto", "chrome", "chromium"})
_LOGIN_TIMEOUT_SECONDS = 300.0
_SETTLE_SECONDS = 1.5


def is_chrome_available() -> bool:
    """Return True if a system Google Chrome binary appears to be installed."""
    if sys.platform == "darwin":
        return Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome").is_file()
    return bool(shutil.which("google-chrome") or shutil.which("google-chrome-stable"))


def _has_auth_cookie(storage_state: dict[str, Any]) -> bool:
    """Return True when storage_state contains at least one core Google session cookie."""
    cookies = storage_state.get("cookies")
    if not isinstance(cookies, list):
        return False
    return any(
        isinstance(cookie, dict)
        and cookie.get("name") in _AUTH_COOKIE_NAMES
        and bool(cookie.get("value"))
        for cookie in cookies
    )


def _is_authenticated_app_url(url: str) -> bool:
    """Return True when url is on an accepted NotebookLM app host (not accounts.google.com)."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return host in _ACCEPTED_APP_HOSTS


class PlaywrightBrowserLoginAdapter:
    """Runs interactive Google login in an isolated Playwright persistent context."""

    def __init__(
        self,
        *,
        browser: str = "auto",
        settle_seconds: float = _SETTLE_SECONDS,
        timeout_seconds: float = _LOGIN_TIMEOUT_SECONDS,
    ) -> None:
        if browser not in _SUPPORTED_BROWSERS:
            raise ValueError(
                f"Unsupported browser '{browser}'. Expected one of: auto, chrome, chromium."
            )
        self.browser = browser
        self.settle_seconds = settle_seconds
        self.timeout_seconds = timeout_seconds

    async def login(
        self,
        profile: str,
        browser_profile_dir: Path,
    ) -> dict[str, Any]:
        """Launch Chrome/Chromium with an isolated user_data_dir and capture storage_state."""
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
                context = await self._launch_context(pw, browser_profile_dir)
                try:
                    page = context.pages[0] if context.pages else await context.new_page()
                    await page.goto(_NOTEBOOKLM_URL, wait_until="commit")
                    await self._wait_for_authenticated_page(page, context)
                    if self.settle_seconds > 0:
                        await asyncio.sleep(self.settle_seconds)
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
                    "Ensure Google Chrome or Playwright Chromium is installed "
                    "(`uv run playwright install chromium`) and complete Google sign-in "
                    "in the opened browser window."
                ),
                details={"profile": profile},
            ) from exc

    async def _launch_context(self, pw: Any, browser_profile_dir: Path) -> Any:
        """Launch persistent context with anti-automation flags and auto Chrome fallback."""
        base_kwargs: dict[str, Any] = {
            "user_data_dir": str(browser_profile_dir),
            "headless": False,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--password-store=basic",
            ],
            "ignore_default_args": ["--enable-automation"],
        }
        use_chrome = self.browser == "chrome" or (
            self.browser == "auto" and is_chrome_available()
        )
        if use_chrome:
            try:
                return await pw.chromium.launch_persistent_context(
                    **base_kwargs,
                    channel="chrome",
                )
            except Exception:
                if self.browser == "chrome":
                    raise
        return await pw.chromium.launch_persistent_context(**base_kwargs)

    async def _wait_for_authenticated_page(self, page: Any, context: Any) -> None:
        """Wait until the browser lands on NotebookLM with valid Google session cookies."""
        deadline = asyncio.get_running_loop().time() + self.timeout_seconds
        while asyncio.get_running_loop().time() < deadline:
            url = getattr(page, "url", "") or ""
            if _is_authenticated_app_url(url):
                state = await context.storage_state()
                if _has_auth_cookie(dict(state)):
                    return
            await asyncio.sleep(0.5)
        raise BrowserLoginError(
            "Timed out waiting for Google sign-in to complete.",
            remediation="Retry `nlm-agy login` and finish signing in within 5 minutes.",
        )
