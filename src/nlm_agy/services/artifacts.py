"""Studio Artifacts lifecycle service: start, status polling, and workspace download."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from nlm_agy.domain.errors import DomainError, LocalFileError, NotFoundError, ValidationError
from nlm_agy.domain.models import (
    ARTIFACT_OPTION_MODELS,
    ArtifactDownloadResult,
    ArtifactKind,
    GenerationJob,
    JobStatus,
)
from nlm_agy.services.context import AppContext


def _slugify_notebook_title(title: str, fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or fallback


def _parse_artifact_kind(kind: ArtifactKind | str) -> ArtifactKind:
    if isinstance(kind, ArtifactKind):
        return kind
    try:
        return ArtifactKind(kind)
    except ValueError as exc:
        allowed = ", ".join(k.value for k in ArtifactKind)
        raise ValidationError(
            f"Unsupported artifact kind '{kind}'. Allowed kinds: {allowed}.",
            details={"kind": kind, "allowed_kinds": [k.value for k in ArtifactKind]},
        ) from exc


def _validate_options(
    kind: ArtifactKind,
    options: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if options is None:
        return None
    model_cls = ARTIFACT_OPTION_MODELS[kind]
    try:
        validated = model_cls.model_validate(options)
    except PydanticValidationError as exc:
        safe_errors = [
            {"loc": list(err["loc"]), "msg": err["msg"], "type": err["type"]}
            for err in exc.errors(include_url=False)
        ]
        raise ValidationError(
            f"Invalid options for artifact kind '{kind.value}': {safe_errors[0]['msg']}",
            details={"kind": kind.value, "errors": safe_errors},
        ) from exc
    dumped = validated.model_dump(mode="json", exclude_none=True)
    return dumped or None


class ArtifactService:
    """Orchestrates non-blocking Studio Artifact generation, polling, and download."""

    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def start(
        self,
        notebook_id: str,
        kind: ArtifactKind | str,
        *,
        instructions: str | None = None,
        language: str | None = None,
        source_ids: list[str] | None = None,
        options: dict[str, Any] | None = None,
        profile: str | None = None,
    ) -> GenerationJob:
        """Validate inputs and start an asynchronous Studio Artifact Generation Job."""
        session = self._ctx.load_active_session(profile)
        artifact_kind = _parse_artifact_kind(kind)
        if language is not None and not language.strip():
            raise ValidationError("language must not be empty when provided.")
        validated_options = _validate_options(artifact_kind, options)
        return await self._ctx.adapter.start_artifact(
            session,
            notebook_id,
            artifact_kind,
            instructions=instructions,
            language=language,
            source_ids=source_ids,
            options=validated_options,
        )

    async def status(
        self,
        notebook_id: str,
        job_id: str,
        *,
        profile: str | None = None,
    ) -> GenerationJob:
        """Poll the current status of a Studio Artifact Generation Job."""
        session = self._ctx.load_active_session(profile)
        return await self._ctx.adapter.get_artifact_status(session, notebook_id, job_id)

    async def download(
        self,
        notebook_id: str,
        artifact_id: str,
        *,
        output_path: str | None = None,
        overwrite: bool = False,
        profile: str | None = None,
    ) -> ArtifactDownloadResult:
        """Download a completed Studio Artifact into the local workspace."""
        session = self._ctx.load_active_session(profile)
        detail = await self._ctx.adapter.get_notebook(session, notebook_id)

        artifact = next((a for a in detail.artifacts if a.id == artifact_id), None)
        if artifact is None:
            raise NotFoundError("StudioArtifact", artifact_id)

        matching_job = next(
            (j for j in detail.jobs if j.artifact is not None and j.artifact.id == artifact_id),
            None,
        )
        if matching_job is not None:
            if matching_job.status == JobStatus.IN_PROGRESS:
                raise DomainError(
                    "ARTIFACT_NOT_READY",
                    f"Studio Artifact '{artifact_id}' is still in progress.",
                    details={"job_id": matching_job.job_id, "status": matching_job.status.value},
                )
            if matching_job.status == JobStatus.FAILED:
                raise DomainError(
                    "ARTIFACT_FAILED",
                    matching_job.error
                    or f"Studio Artifact '{artifact_id}' generation failed.",
                    details={"job_id": matching_job.job_id, "status": matching_job.status.value},
                )

        workspace = (self._ctx.workspace_dir or Path.cwd()).resolve()
        if output_path is not None:
            if not output_path.strip():
                raise ValidationError("output_path must not be empty when provided.")
            candidate = Path(output_path)
            raw_dest = candidate if candidate.is_absolute() else workspace / candidate
            destination = raw_dest.resolve()
        else:
            notebook_slug = _slugify_notebook_title(detail.notebook.title, notebook_id)
            filename = f"{artifact.kind.value}-{artifact.id}.{artifact.extension}"
            destination = (
                workspace / "artifacts" / "notebooklm" / notebook_slug / filename
            ).resolve()

        if destination.exists() and not overwrite:
            raise LocalFileError(
                "FILE_EXISTS",
                f"Refusing to overwrite existing file '{destination}' without overwrite=True.",
                path=str(destination),
            )

        destination.parent.mkdir(parents=True, exist_ok=True)
        return await self._ctx.adapter.download_artifact(
            session,
            notebook_id,
            artifact_id,
            destination,
        )
