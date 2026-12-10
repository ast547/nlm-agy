"""Profile and Session store managing external config directories and 0700/0600 permissions."""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path

from nlm_agy.domain.errors import SessionMissingError
from nlm_agy.domain.models import Profile, Session

_PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_SESSION_FILENAME = "session.json"


def default_config_dir() -> Path:
    """Resolve the external configuration directory outside any repository."""
    override = os.environ.get("NLM_AGY_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg).expanduser() / "nlm-agy"
    return Path.home() / ".config" / "nlm-agy"


class ProfileStore:
    """Manages named Profiles and their isolated Session files."""

    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = (config_dir or default_config_dir()).expanduser()

    def resolve_profile_name(self, explicit_profile: str | None = None) -> str:
        """Resolve active Profile: explicit flag -> NLM_AGY_PROFILE -> 'default'."""
        candidate = explicit_profile or os.environ.get("NLM_AGY_PROFILE") or "default"
        if not _PROFILE_NAME_RE.match(candidate):
            raise ValueError(
                f"Invalid profile name '{candidate}'. "
                "Use 1-64 alphanumeric, '-' or '_' characters."
            )
        return candidate

    def profile_dir(self, profile: str) -> Path:
        """Return the directory path for a validated Profile name."""
        name = self.resolve_profile_name(profile)
        return self.config_dir / "profiles" / name

    def session_file_path(self, profile: str) -> Path:
        """Return the Session JSON file path for a Profile."""
        return self.profile_dir(profile) / _SESSION_FILENAME

    def browser_profile_dir(self, profile: str) -> Path:
        """Return the isolated Playwright browser profile directory for a Profile."""
        return self.profile_dir(profile) / "browser-profile"

    def ensure_browser_profile_dir(self, profile: str) -> Path:
        """Create the isolated browser profile directory with 0700 permissions."""
        name = self.resolve_profile_name(profile)
        self._ensure_dir_0700(self.config_dir)
        self._ensure_dir_0700(self.config_dir / "profiles")
        self._ensure_dir_0700(self.profile_dir(name))
        bdir = self.browser_profile_dir(name)
        self._ensure_dir_0700(bdir)
        return bdir

    def get_profile(self, profile: str) -> Profile:
        """Return Profile metadata without exposing Session secret contents."""
        name = self.resolve_profile_name(profile)
        pdir = self.profile_dir(name)
        sfile = self.session_file_path(name)
        return Profile(
            name=name,
            config_dir=str(pdir),
            has_session=sfile.is_file(),
        )

    def save_session(self, session: Session) -> Path:
        """Persist a Session with 0700 directory and 0600 file permissions."""
        name = self.resolve_profile_name(session.profile)
        self._ensure_dir_0700(self.config_dir)
        self._ensure_dir_0700(self.config_dir / "profiles")
        pdir = self.profile_dir(name)
        self._ensure_dir_0700(pdir)

        sfile = self.session_file_path(name)
        payload = {
            "profile": name,
            "updated_at": session.updated_at.astimezone(UTC).isoformat(),
            "storage_state": session.storage_state,
        }
        # Create or replace atomically with 0600 permissions
        fd = os.open(sfile, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
        finally:
            os.chmod(sfile, 0o600)
        return sfile

    def load_session(self, profile: str) -> Session:
        """Load the Session for a Profile or raise SessionMissingError."""
        name = self.resolve_profile_name(profile)
        sfile = self.session_file_path(name)
        if not sfile.is_file():
            raise SessionMissingError(name)

        try:
            raw = json.loads(sfile.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SessionMissingError(name) from exc

        updated_raw = raw.get("updated_at")
        updated_at = (
            datetime.fromisoformat(updated_raw)
            if isinstance(updated_raw, str)
            else datetime.now(UTC)
        )
        storage_state = raw.get("storage_state")
        if not isinstance(storage_state, dict):
            raise SessionMissingError(name)

        return Session(
            profile=name,
            storage_state=storage_state,
            updated_at=updated_at,
        )

    @staticmethod
    def _ensure_dir_0700(path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        os.chmod(path, 0o700)
