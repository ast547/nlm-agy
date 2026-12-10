"""Regression tests for PlaywrightBrowserLoginAdapter and login --fresh/--browser."""

from __future__ import annotations

import stat
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from nlm_agy.cli.app import create_cli_app
from nlm_agy.domain.fakes import FakeBrowserLoginAdapter, FakeNotebookAdapter
from nlm_agy.services.context import AppContext
from nlm_agy.storage import browser_login as browser_login_mod
from nlm_agy.storage.browser_login import PlaywrightBrowserLoginAdapter
from nlm_agy.storage.profiles import ProfileStore


class _FakePage:
    def __init__(self, urls: list[str]) -> None:
        self._urls = urls
        self._idx = 0
        self.goto_calls: list[tuple[str, str | None]] = []

    @property
    def url(self) -> str:
        val = self._urls[min(self._idx, len(self._urls) - 1)]
        self.advance()
        return val

    async def goto(self, url: str, wait_until: str | None = None) -> None:
        self.goto_calls.append((url, wait_until))

    def advance(self) -> None:
        if self._idx < len(self._urls) - 1:
            self._idx += 1


class _FakeContext:
    def __init__(self, page: _FakePage, states: list[dict[str, Any]]) -> None:
        self.pages = [page]
        self._page = page
        self._states = states
        self._state_idx = 0
        self.closed = False

    async def new_page(self) -> _FakePage:
        return self._page

    async def storage_state(self) -> dict[str, Any]:
        state = self._states[min(self._state_idx, len(self._states) - 1)]
        if self._state_idx < len(self._states) - 1:
            self._state_idx += 1
        self._page.advance()
        return state

    async def close(self) -> None:
        self.closed = True


class _FakeChromium:
    def __init__(
        self,
        context: _FakeContext,
        *,
        fail_channels: set[str] | None = None,
    ) -> None:
        self._context = context
        self._fail_channels = fail_channels or set()
        self.launch_calls: list[dict[str, Any]] = []

    async def launch_persistent_context(self, **kwargs: Any) -> _FakeContext:
        self.launch_calls.append(kwargs)
        channel = kwargs.get("channel")
        if isinstance(channel, str) and channel in self._fail_channels:
            raise RuntimeError(f"Failed to launch channel {channel}")
        return self._context


class _FakePlaywrightManager:
    def __init__(self, chromium: _FakeChromium) -> None:
        self._pw = types.SimpleNamespace(chromium=chromium)

    async def __aenter__(self) -> Any:
        return self._pw

    async def __aexit__(self, *_args: Any) -> None:
        return None


def _install_fake_playwright(
    monkeypatch: pytest.MonkeyPatch,
    chromium: _FakeChromium,
) -> None:
    fake_async_api = types.ModuleType("playwright.async_api")
    fake_async_api.async_playwright = lambda: _FakePlaywrightManager(chromium)  # type: ignore[attr-defined]
    fake_playwright_pkg = types.ModuleType("playwright")
    fake_playwright_pkg.async_api = fake_async_api  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "playwright", fake_playwright_pkg)
    monkeypatch.setitem(sys.modules, "playwright.async_api", fake_async_api)


async def test_launch_uses_chrome_channel_and_anti_automation_flags_in_auto_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = _FakePage(["https://notebooklm.google.com/"])
    ctx = _FakeContext(
        page,
        [{"cookies": [{"name": "SID", "value": "sid-ok"}], "origins": []}],
    )
    chromium = _FakeChromium(ctx)
    _install_fake_playwright(monkeypatch, chromium)
    monkeypatch.setattr(browser_login_mod, "is_chrome_available", lambda: True)

    adapter = PlaywrightBrowserLoginAdapter(
        browser="auto",
        settle_seconds=0.0,
        timeout_seconds=2.0,
    )
    state = await adapter.login("default", tmp_path / "browser")

    assert state == {"cookies": [{"name": "SID", "value": "sid-ok"}], "origins": []}
    assert len(chromium.launch_calls) == 1
    kwargs = chromium.launch_calls[0]
    assert kwargs["channel"] == "chrome"
    assert kwargs["headless"] is False
    assert kwargs["ignore_default_args"] == ["--enable-automation"]
    assert "--disable-blink-features=AutomationControlled" in kwargs["args"]
    assert "--password-store=basic" in kwargs["args"]
    assert page.goto_calls == [("https://notebooklm.google.com/", "commit")]
    assert ctx.closed is True


async def test_auto_mode_falls_back_to_chromium_when_chrome_launch_fails_and_chromium_omits_channel(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = _FakePage(["https://notebooklm.google.com/"])
    ctx = _FakeContext(
        page,
        [{"cookies": [{"name": "__Secure-1PSID", "value": "psid-ok"}], "origins": []}],
    )
    chromium = _FakeChromium(ctx, fail_channels={"chrome"})
    _install_fake_playwright(monkeypatch, chromium)
    monkeypatch.setattr(browser_login_mod, "is_chrome_available", lambda: True)

    adapter = PlaywrightBrowserLoginAdapter(
        browser="auto",
        settle_seconds=0.0,
        timeout_seconds=2.0,
    )
    await adapter.login("default", tmp_path / "browser")

    assert len(chromium.launch_calls) == 2
    assert chromium.launch_calls[0].get("channel") == "chrome"
    assert "channel" not in chromium.launch_calls[1]
    assert chromium.launch_calls[1]["ignore_default_args"] == ["--enable-automation"]

    chromium_only = _FakeChromium(ctx)
    _install_fake_playwright(monkeypatch, chromium_only)
    explicit = PlaywrightBrowserLoginAdapter(browser="chromium", settle_seconds=0.0)
    await explicit.login("default", tmp_path / "browser")
    assert len(chromium_only.launch_calls) == 1
    assert "channel" not in chromium_only.launch_calls[0]


async def test_waits_for_auth_cookies_and_accepts_notebook_google_com(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = _FakePage(
        [
            "https://notebooklm.google.com/",
            "https://accounts.google.com/v3/signin/identifier",
            "https://notebook.google.com/",
        ]
    )
    ctx = _FakeContext(
        page,
        [
            {"cookies": [], "origins": []},
            {"cookies": [], "origins": []},
            {"cookies": [{"name": "__Secure-1PSID", "value": "psid-ok"}], "origins": []},
        ],
    )
    chromium = _FakeChromium(ctx)
    _install_fake_playwright(monkeypatch, chromium)
    monkeypatch.setattr(browser_login_mod, "is_chrome_available", lambda: False)

    adapter = PlaywrightBrowserLoginAdapter(
        browser="auto",
        settle_seconds=0.0,
        timeout_seconds=2.0,
    )
    state = await adapter.login("default", tmp_path / "browser")

    assert state["cookies"] == [{"name": "__Secure-1PSID", "value": "psid-ok"}]


def test_cli_login_fresh_clears_only_target_browser_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    work_browser = store.ensure_browser_profile_dir("work")
    stale_marker = work_browser / "stale-lock"
    stale_marker.write_text("stale", encoding="utf-8")

    other_browser = store.ensure_browser_profile_dir("research")
    other_marker = other_browser / "keep-me"
    other_marker.write_text("keep", encoding="utf-8")

    fake_login = FakeBrowserLoginAdapter(
        storage_state={"cookies": [{"name": "SID", "value": "fresh-cookie"}]}
    )

    def context_factory(profile: str | None) -> AppContext:
        return AppContext(
            profile_store=store,
            adapter=FakeNotebookAdapter(),
            browser_login=fake_login,
            default_profile=profile,
        )

    app = create_cli_app(context_factory=context_factory)
    runner = CliRunner()
    result = runner.invoke(app, ["login", "--profile", "work", "--fresh"])

    assert result.exit_code == 0
    assert not stale_marker.exists()
    assert other_marker.exists()
    assert stat.S_IMODE(work_browser.stat().st_mode) == 0o700
    assert store.load_session("work").storage_state == {
        "cookies": [{"name": "SID", "value": "fresh-cookie"}]
    }
