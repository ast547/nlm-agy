"""Session readiness service."""

from __future__ import annotations

from nlm_agy.domain.errors import SessionExpiredError, SessionMissingError
from nlm_agy.domain.models import SessionState, SessionStatusReport
from nlm_agy.services.context import AppContext


class SessionService:
    """Checks Profile Session presence and live readiness via NotebookAdapter."""

    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def get_status(self, profile: str | None = None) -> SessionStatusReport:
        """Inspect Profile Session state without ever raising on missing/expired sessions."""
        name = self._ctx.resolve_profile(profile)
        try:
            session = self._ctx.profile_store.load_session(name)
        except SessionMissingError as exc:
            return SessionStatusReport(
                profile=name,
                state=SessionState.MISSING,
                ready=False,
                message=exc.message,
                remediation=exc.remediation,
            )

        try:
            valid = await self._ctx.adapter.check_session(session)
        except SessionExpiredError as exc:
            return SessionStatusReport(
                profile=name,
                state=SessionState.EXPIRED,
                ready=False,
                message=exc.message,
                remediation=exc.remediation,
                updated_at=session.updated_at,
            )

        if not valid:
            expired = SessionExpiredError(name)
            return SessionStatusReport(
                profile=name,
                state=SessionState.EXPIRED,
                ready=False,
                message=expired.message,
                remediation=expired.remediation,
                updated_at=session.updated_at,
            )

        return SessionStatusReport(
            profile=name,
            state=SessionState.VALID,
            ready=True,
            message=f"Profile '{name}' session is valid and ready.",
            updated_at=session.updated_at,
        )

    async def require_ready(self, profile: str | None = None) -> SessionStatusReport:
        """Verify Session readiness or raise SessionMissingError / SessionExpiredError."""
        name = self._ctx.resolve_profile(profile)
        session = self._ctx.profile_store.load_session(name)
        valid = await self._ctx.adapter.check_session(session)
        if not valid:
            raise SessionExpiredError(name)
        return SessionStatusReport(
            profile=name,
            state=SessionState.VALID,
            ready=True,
            message=f"Profile '{name}' session is valid and ready.",
            updated_at=session.updated_at,
        )
