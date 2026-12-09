"""Structured domain errors for nlm-agy."""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """Base structured error surfaced across MCP and CLI boundaries."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.remediation = remediation
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        """Serialize error to a structured dictionary without leaking secrets."""
        payload: dict[str, Any] = {
            "error": True,
            "code": self.code,
            "message": self.message,
        }
        if self.remediation is not None:
            payload["remediation"] = self.remediation
        if self.details:
            payload["details"] = self.details
        return payload


class SessionMissingError(DomainError):
    """Raised when no persisted Session exists for the active Profile."""

    def __init__(self, profile: str) -> None:
        cmd = f"nlm-agy login --profile {profile}"
        super().__init__(
            code="SESSION_MISSING",
            message=f"No session found for profile '{profile}'.",
            remediation=f"Run `{cmd}` in your terminal to authenticate.",
            details={"profile": profile, "login_command": cmd},
        )


class SessionExpiredError(DomainError):
    """Raised when the persisted Session for the active Profile is expired or rejected."""

    def __init__(self, profile: str) -> None:
        cmd = f"nlm-agy login --profile {profile}"
        super().__init__(
            code="SESSION_EXPIRED",
            message=f"Session for profile '{profile}' has expired or is invalid.",
            remediation=f"Run `{cmd}` in your terminal to re-authenticate.",
            details={"profile": profile, "login_command": cmd},
        )


class NotFoundError(DomainError):
    """Raised when a Notebook, Source, or Generation Job cannot be found."""

    def __init__(self, entity: str, entity_id: str) -> None:
        super().__init__(
            code="NOT_FOUND",
            message=f"{entity} '{entity_id}' was not found.",
            details={"entity": entity, "id": entity_id},
        )


class ValidationError(DomainError):
    """Raised when caller input fails domain validation."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="VALIDATION_ERROR",
            message=message,
            details=details,
        )


class LocalFileError(DomainError):
    """Raised when a local file operation fails (missing file, unreadable, or overwrite guard)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        path: str | None = None,
    ) -> None:
        super().__init__(
            code=code,
            message=message,
            details={"path": path} if path is not None else None,
        )


class BrowserLoginError(DomainError):
    """Raised when interactive browser login fails or is cancelled."""

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            code="BROWSER_LOGIN_FAILED",
            message=message,
            remediation=remediation,
            details=details,
        )
