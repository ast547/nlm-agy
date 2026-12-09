"""Source ingestion service for polymorphic batch uploads and indexing waits."""

from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from nlm_agy.domain.errors import DomainError, LocalFileError, ValidationError
from nlm_agy.domain.models import Source, SourceDescriptor, SourceKind, SourceStatus
from nlm_agy.services.context import AppContext

DEFAULT_WAIT_TIMEOUT_SECONDS = 60.0
MAX_WAIT_TIMEOUT_SECONDS = 600.0


class SourceBatchSuccess(BaseModel):
    """Per-item success entry returned by SourceService.add_sources."""

    index: int
    source: Source


class SourceBatchFailure(BaseModel):
    """Per-item failure entry returned by SourceService.add_sources."""

    index: int
    kind: SourceKind
    target: str
    code: str
    reason: str


class SourceBatchResult(BaseModel):
    """Structured batch ingestion result with isolated succeeded and failed lists."""

    notebook_id: str
    wait: bool
    succeeded: list[SourceBatchSuccess] = Field(default_factory=list)
    failed: list[SourceBatchFailure] = Field(default_factory=list)


def _descriptor_target(descriptor: SourceDescriptor) -> str:
    if descriptor.kind == SourceKind.FILE:
        return descriptor.path or ""
    if descriptor.kind in (SourceKind.WEB_URL, SourceKind.YOUTUBE_URL):
        return descriptor.url or ""
    return descriptor.title or ""


def validate_raw_descriptor(raw: Any, index: int) -> SourceDescriptor:
    """Validate and normalize a raw descriptor dict into a typed SourceDescriptor."""
    if not isinstance(raw, dict):
        raise ValidationError(
            f"Source descriptor at index {index} must be an object.",
            details={"index": index},
        )

    raw_kind = raw.get("kind")
    if not isinstance(raw_kind, str):
        allowed = ", ".join(k.value for k in SourceKind)
        raise ValidationError(
            f"Invalid source kind {raw_kind!r} at index {index}. Expected one of: {allowed}.",
            details={"index": index, "kind": raw_kind},
        )
    try:
        kind = SourceKind(raw_kind)
    except ValueError as exc:
        allowed = ", ".join(k.value for k in SourceKind)
        raise ValidationError(
            f"Invalid source kind {raw_kind!r} at index {index}. Expected one of: {allowed}.",
            details={"index": index, "kind": raw_kind},
        ) from exc

    if kind == SourceKind.FILE:
        file_path = raw.get("file_path") if "file_path" in raw else raw.get("path")
        if not isinstance(file_path, str) or not file_path.strip():
            raise ValidationError(
                f"Source at index {index} with kind 'file' requires a non-empty 'file_path'.",
                details={"index": index, "kind": kind.value},
            )
        title = raw.get("title")
        if title is not None and not isinstance(title, str):
            raise ValidationError(
                f"Source at index {index} has invalid 'title'; expected string.",
                details={"index": index, "kind": kind.value},
            )
        return SourceDescriptor(kind=kind, path=file_path, title=title)

    if kind in (SourceKind.WEB_URL, SourceKind.YOUTUBE_URL):
        url_key = "youtube_url" if kind == SourceKind.YOUTUBE_URL and "url" not in raw else "url"
        url = raw.get(url_key)
        if not isinstance(url, str) or not url.strip():
            raise ValidationError(
                f"Source at index {index} with kind '{kind.value}' requires a non-empty 'url'.",
                details={"index": index, "kind": kind.value},
            )
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValidationError(
                f"Source at index {index} has invalid URL '{url}'; must start with http:// or https://.",
                details={"index": index, "kind": kind.value, "url": url},
            )
        title = raw.get("title")
        if title is not None and not isinstance(title, str):
            raise ValidationError(
                f"Source at index {index} has invalid 'title'; expected string.",
                details={"index": index, "kind": kind.value},
            )
        return SourceDescriptor(kind=kind, url=url, title=title)

    # SourceKind.TEXT
    title = raw.get("title")
    content = raw.get("content") if "content" in raw else raw.get("text")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError(
            f"Source at index {index} with kind 'text' requires a non-empty 'title'.",
            details={"index": index, "kind": kind.value},
        )
    if not isinstance(content, str) or not content.strip():
        raise ValidationError(
            f"Source at index {index} with kind 'text' requires non-empty 'content'.",
            details={"index": index, "kind": kind.value},
        )
    return SourceDescriptor(kind=kind, title=title, content=content)


def validate_local_files(descriptors: list[SourceDescriptor]) -> None:
    """Verify all local file descriptors exist and are readable before any adapter call."""
    for descriptor in descriptors:
        if descriptor.kind != SourceKind.FILE:
            continue
        assert descriptor.path is not None
        path = Path(descriptor.path).expanduser()
        if not path.exists():
            raise LocalFileError(
                "FILE_NOT_FOUND",
                f"Local file '{descriptor.path}' does not exist.",
                path=descriptor.path,
            )
        if not path.is_file():
            raise LocalFileError(
                "FILE_NOT_READABLE",
                f"Local path '{descriptor.path}' is not a regular file.",
                path=descriptor.path,
            )
        if not os.access(path, os.R_OK):
            raise LocalFileError(
                "FILE_NOT_READABLE",
                f"Local file '{descriptor.path}' is not readable.",
                path=descriptor.path,
            )
        try:
            with path.open("rb") as fh:
                fh.read(1)
        except OSError as exc:
            raise LocalFileError(
                "FILE_NOT_READABLE",
                f"Local file '{descriptor.path}' cannot be read: {exc}",
                path=descriptor.path,
            ) from exc


class SourceService:
    """Orchestrates validated batch Source ingestion and bounded indexing waits."""

    def __init__(self, ctx: AppContext, *, poll_interval_seconds: float = 0.05) -> None:
        self._ctx = ctx
        self._poll_interval = poll_interval_seconds

    async def add_sources(
        self,
        notebook_id: str,
        raw_sources: list[Any],
        *,
        wait: bool = True,
        timeout_seconds: float = DEFAULT_WAIT_TIMEOUT_SECONDS,
        profile: str | None = None,
    ) -> SourceBatchResult:
        """Validate, upload, and optionally wait for indexing of a batch of Sources."""
        if not notebook_id or not notebook_id.strip():
            raise ValidationError("notebook_id must be a non-empty string.")
        if not raw_sources:
            raise ValidationError("sources must be a non-empty list of Source descriptors.")
        if timeout_seconds <= 0 or timeout_seconds > MAX_WAIT_TIMEOUT_SECONDS:
            raise ValidationError(
                f"timeout_seconds must be between 0 and {MAX_WAIT_TIMEOUT_SECONDS}.",
                details={"timeout_seconds": timeout_seconds},
            )

        descriptors = [
            validate_raw_descriptor(item, index) for index, item in enumerate(raw_sources)
        ]
        validate_local_files(descriptors)

        session = self._ctx.load_active_session(profile)
        # Ensure session is valid and notebook exists before per-item uploads.
        await self._ctx.adapter.get_notebook(session, notebook_id)

        succeeded: list[SourceBatchSuccess] = []
        failed: list[SourceBatchFailure] = []
        pending_wait: list[tuple[int, SourceDescriptor, Source]] = []

        for index, descriptor in enumerate(descriptors):
            try:
                source = await self._ctx.adapter.add_source(session, notebook_id, descriptor)
            except DomainError as exc:
                if exc.code in ("SESSION_MISSING", "SESSION_EXPIRED"):
                    raise
                failed.append(
                    SourceBatchFailure(
                        index=index,
                        kind=descriptor.kind,
                        target=_descriptor_target(descriptor),
                        code=exc.code,
                        reason=exc.message,
                    )
                )
                continue
            except Exception as exc:
                failed.append(
                    SourceBatchFailure(
                        index=index,
                        kind=descriptor.kind,
                        target=_descriptor_target(descriptor),
                        code="SOURCE_ADD_FAILED",
                        reason=str(exc),
                    )
                )
                continue

            if not wait or source.status == SourceStatus.READY:
                if source.status == SourceStatus.FAILED:
                    failed.append(
                        SourceBatchFailure(
                            index=index,
                            kind=descriptor.kind,
                            target=_descriptor_target(descriptor),
                            code="SOURCE_INDEXING_FAILED",
                            reason=f"Source '{source.title}' failed indexing.",
                        )
                    )
                else:
                    succeeded.append(SourceBatchSuccess(index=index, source=source))
            elif source.status == SourceStatus.FAILED:
                failed.append(
                    SourceBatchFailure(
                        index=index,
                        kind=descriptor.kind,
                        target=_descriptor_target(descriptor),
                        code="SOURCE_INDEXING_FAILED",
                        reason=f"Source '{source.title}' failed indexing.",
                    )
                )
            else:
                pending_wait.append((index, descriptor, source))

        if wait and pending_wait:
            deadline = time.monotonic() + timeout_seconds
            while pending_wait:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    for index, descriptor, source in pending_wait:
                        failed.append(
                            SourceBatchFailure(
                                index=index,
                                kind=descriptor.kind,
                                target=_descriptor_target(descriptor),
                                code="INDEXING_TIMEOUT",
                                reason=(
                                    f"Source '{source.title}' (id={source.id}) did not finish "
                                    f"indexing within {timeout_seconds}s."
                                ),
                            )
                        )
                    break

                await asyncio.sleep(min(self._poll_interval, remaining))
                still_pending: list[tuple[int, SourceDescriptor, Source]] = []
                for index, descriptor, source in pending_wait:
                    try:
                        current = await self._ctx.adapter.get_source(
                            session, notebook_id, source.id
                        )
                    except DomainError as exc:
                        if exc.code in ("SESSION_MISSING", "SESSION_EXPIRED"):
                            raise
                        failed.append(
                            SourceBatchFailure(
                                index=index,
                                kind=descriptor.kind,
                                target=_descriptor_target(descriptor),
                                code=exc.code,
                                reason=exc.message,
                            )
                        )
                        continue

                    if current.status == SourceStatus.READY:
                        succeeded.append(SourceBatchSuccess(index=index, source=current))
                    elif current.status == SourceStatus.FAILED:
                        failed.append(
                            SourceBatchFailure(
                                index=index,
                                kind=descriptor.kind,
                                target=_descriptor_target(descriptor),
                                code="SOURCE_INDEXING_FAILED",
                                reason=f"Source '{current.title}' failed indexing.",
                            )
                        )
                    else:
                        still_pending.append((index, descriptor, current))
                pending_wait = still_pending

        succeeded.sort(key=lambda item: item.index)
        failed.sort(key=lambda item: item.index)
        return SourceBatchResult(
            notebook_id=notebook_id,
            wait=wait,
            succeeded=succeeded,
            failed=failed,
        )
