"""Concrete NotebookAdapter wrapping notebooklm-py (per ADR 0001).

All third-party `notebooklm` imports are strictly confined to this module.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from enum import Enum
from pathlib import Path
from typing import Any, cast

import notebooklm
from notebooklm.auth import AuthTokens, extract_cookies_from_storage, fetch_tokens

from nlm_agy.domain.errors import (
    DomainError,
    NotFoundError,
    SessionExpiredError,
    ValidationError,
)
from nlm_agy.domain.models import (
    ArtifactDownloadResult,
    ArtifactKind,
    Citation,
    GenerationJob,
    GroundedAnswer,
    JobStatus,
    Notebook,
    NotebookDetail,
    Session,
    Source,
    SourceDescriptor,
    SourceKind,
    SourceStatus,
    StudioArtifact,
)

ClientContextFactory = Callable[[Session], AbstractAsyncContextManager[Any]]

_ARTIFACT_EXTENSIONS: dict[ArtifactKind, str] = {
    ArtifactKind.VIDEO: "mp4",
    ArtifactKind.AUDIO: "m4a",
    ArtifactKind.REPORT: "md",
    ArtifactKind.MIND_MAP: "json",
    ArtifactKind.SLIDE_DECK: "pdf",
    ArtifactKind.INFOGRAPHIC: "png",
    ArtifactKind.QUIZ: "json",
    ArtifactKind.FLASHCARDS: "json",
    ArtifactKind.DATA_TABLE: "csv",
}

_DOWNLOAD_METHOD_NAMES: dict[ArtifactKind, str] = {
    ArtifactKind.VIDEO: "download_video",
    ArtifactKind.AUDIO: "download_audio",
    ArtifactKind.REPORT: "download_report",
    ArtifactKind.MIND_MAP: "download_mind_map",
    ArtifactKind.SLIDE_DECK: "download_slide_deck",
    ArtifactKind.INFOGRAPHIC: "download_infographic",
    ArtifactKind.QUIZ: "download_quiz",
    ArtifactKind.FLASHCARDS: "download_flashcards",
    ArtifactKind.DATA_TABLE: "download_data_table",
}

_NLM_ARTIFACT_TYPE_MAP: dict[notebooklm.ArtifactType, ArtifactKind] = {
    notebooklm.ArtifactType.VIDEO: ArtifactKind.VIDEO,
    notebooklm.ArtifactType.AUDIO: ArtifactKind.AUDIO,
    notebooklm.ArtifactType.REPORT: ArtifactKind.REPORT,
    notebooklm.ArtifactType.MIND_MAP: ArtifactKind.MIND_MAP,
    notebooklm.ArtifactType.SLIDE_DECK: ArtifactKind.SLIDE_DECK,
    notebooklm.ArtifactType.INFOGRAPHIC: ArtifactKind.INFOGRAPHIC,
    notebooklm.ArtifactType.QUIZ: ArtifactKind.QUIZ,
    notebooklm.ArtifactType.FLASHCARDS: ArtifactKind.FLASHCARDS,
    notebooklm.ArtifactType.DATA_TABLE: ArtifactKind.DATA_TABLE,
}


def _translate_notebook(nb: notebooklm.Notebook) -> Notebook:
    return Notebook(
        id=nb.id,
        title=nb.title,
        source_count=nb.sources_count,
        created_at=nb.created_at,
        updated_at=nb.modified_at,
    )


def _translate_source_kind(src: notebooklm.Source) -> SourceKind:
    kind = src.kind
    if kind == notebooklm.SourceType.YOUTUBE:
        return SourceKind.YOUTUBE_URL
    if kind == notebooklm.SourceType.WEB_PAGE:
        return SourceKind.WEB_URL
    if kind == notebooklm.SourceType.PASTED_TEXT:
        return SourceKind.TEXT
    return SourceKind.FILE


def _translate_source_status(status: notebooklm.SourceStatus) -> SourceStatus:
    if status == notebooklm.SourceStatus.READY:
        return SourceStatus.READY
    if status == notebooklm.SourceStatus.ERROR:
        return SourceStatus.FAILED
    return SourceStatus.INDEXING


def _translate_source(notebook_id: str, src: notebooklm.Source) -> Source:
    return Source(
        id=src.id,
        notebook_id=notebook_id,
        title=src.title or src.url or src.id,
        kind=_translate_source_kind(src),
        status=_translate_source_status(src.status),
        url=src.url,
    )


def _translate_artifact_and_job(
    notebook_id: str,
    art: notebooklm.Artifact,
) -> tuple[StudioArtifact, GenerationJob] | None:
    kind = _NLM_ARTIFACT_TYPE_MAP.get(art.kind)
    if kind is None:
        return None
    artifact = StudioArtifact(
        id=art.id,
        notebook_id=notebook_id,
        kind=kind,
        title=art.title,
        extension=_ARTIFACT_EXTENSIONS[kind],
        created_at=art.created_at,
    )
    if art.is_completed:
        job_status = JobStatus.COMPLETED
    elif art.is_failed:
        job_status = JobStatus.FAILED
    else:
        job_status = JobStatus.IN_PROGRESS
    job = GenerationJob(
        job_id=art.id,
        notebook_id=notebook_id,
        kind=kind,
        status=job_status,
        artifact=artifact if job_status == JobStatus.COMPLETED else None,
    )
    return artifact, job


def _enum_member[E: Enum](enum_cls: type[E], value: str | None) -> E | None:
    if value is None:
        return None
    try:
        return enum_cls[value.upper()]
    except KeyError:
        return enum_cls(value)


def _translate_citation(ref: notebooklm.ChatReference) -> Citation:
    return Citation(
        source_id=ref.source_id,
        excerpt=ref.cited_text or "",
        start_index=ref.start_char,
        end_index=ref.end_char,
    )


def _translate_generation_status(
    notebook_id: str,
    kind: ArtifactKind,
    gen_status: notebooklm.GenerationStatus,
    *,
    artifact_title: str | None = None,
) -> GenerationJob:
    if gen_status.is_complete:
        status = JobStatus.COMPLETED
    elif gen_status.is_failed:
        status = JobStatus.FAILED
    else:
        status = JobStatus.IN_PROGRESS

    artifact = (
        StudioArtifact(
            id=gen_status.task_id,
            notebook_id=notebook_id,
            kind=kind,
            title=artifact_title,
            extension=_ARTIFACT_EXTENSIONS[kind],
        )
        if status == JobStatus.COMPLETED
        else None
    )
    return GenerationJob(
        job_id=gen_status.task_id,
        notebook_id=notebook_id,
        kind=kind,
        status=status,
        artifact=artifact,
        error=gen_status.error,
    )


class NotebooklmPyAdapter:
    """Sole concrete NotebookAdapter backed by `notebooklm-py`."""

    def __init__(self, client_factory: ClientContextFactory | None = None) -> None:
        self._client_factory = client_factory

    @asynccontextmanager
    async def _open_client(self, session: Session) -> AsyncIterator[Any]:
        if self._client_factory is not None:
            try:
                async with self._client_factory(session) as client:
                    yield client
            except DomainError:
                raise
            except (notebooklm.AuthError, notebooklm.AuthExtractionError) as exc:
                raise SessionExpiredError(session.profile) from exc
            return

        try:
            cookies = extract_cookies_from_storage(session.storage_state)
            csrf_token, session_id = await fetch_tokens(cookies)
            auth = AuthTokens(
                cookies=cast(Any, cookies),
                csrf_token=csrf_token,
                session_id=session_id,
            )
        except (ValueError, notebooklm.AuthError, notebooklm.AuthExtractionError) as exc:
            raise SessionExpiredError(session.profile) from exc

        async with notebooklm.NotebookLMClient(auth) as client:
            yield client

    @staticmethod
    def _map_error(
        exc: Exception,
        session: Session,
        *,
        entity: str | None = None,
        entity_id: str | None = None,
    ) -> DomainError:
        if isinstance(exc, DomainError):
            return exc
        if isinstance(exc, (notebooklm.AuthError, notebooklm.AuthExtractionError)):
            return SessionExpiredError(session.profile)
        if isinstance(exc, notebooklm.NotebookNotFoundError):
            return NotFoundError("Notebook", entity_id or "")
        if isinstance(exc, notebooklm.SourceNotFoundError):
            return NotFoundError("Source", entity_id or "")
        if isinstance(exc, notebooklm.ArtifactNotFoundError):
            return NotFoundError("StudioArtifact", entity_id or "")
        if isinstance(exc, notebooklm.NotFoundError):
            return NotFoundError(entity or "Resource", entity_id or "")
        if isinstance(exc, notebooklm.ArtifactNotReadyError):
            return DomainError("ARTIFACT_NOT_READY", str(exc))
        if isinstance(exc, notebooklm.ValidationError):
            return ValidationError(str(exc))
        if isinstance(exc, notebooklm.NotebookLMError):
            return DomainError("UPSTREAM_ERROR", str(exc))
        return DomainError("UPSTREAM_ERROR", str(exc))

    async def check_session(self, session: Session) -> bool:
        """Verify whether the given Session is accepted by NotebookLM."""
        try:
            async with self._open_client(session) as client:
                await client.notebooks.list()
            return True
        except SessionExpiredError:
            return False
        except (notebooklm.AuthError, notebooklm.AuthExtractionError):
            return False

    async def list_notebooks(
        self,
        session: Session,
        query: str | None = None,
    ) -> list[Notebook]:
        """List available Notebooks, optionally filtered by title query."""
        try:
            async with self._open_client(session) as client:
                notebooks = await client.notebooks.list()
        except Exception as exc:
            raise self._map_error(exc, session) from exc

        result = [_translate_notebook(nb) for nb in notebooks]
        if query:
            needle = query.lower()
            result = [nb for nb in result if needle in nb.title.lower()]
        return result

    async def get_notebook(
        self,
        session: Session,
        notebook_id: str,
    ) -> NotebookDetail:
        """Fetch detailed metadata, Sources, Studio Artifacts, and Generation Jobs."""
        try:
            async with self._open_client(session) as client:
                nb = await client.notebooks.get(notebook_id)
                sources = await client.sources.list(notebook_id)
                artifacts = await client.artifacts.list(notebook_id)
        except Exception as exc:
            raise self._map_error(exc, session, entity="Notebook", entity_id=notebook_id) from exc

        domain_sources = [_translate_source(notebook_id, src) for src in sources]
        domain_artifacts: list[StudioArtifact] = []
        domain_jobs: list[GenerationJob] = []
        for art in artifacts:
            translated = _translate_artifact_and_job(notebook_id, art)
            if translated is not None:
                domain_art, domain_job = translated
                domain_artifacts.append(domain_art)
                domain_jobs.append(domain_job)

        return NotebookDetail(
            notebook=_translate_notebook(nb),
            sources=domain_sources,
            artifacts=domain_artifacts,
            jobs=domain_jobs,
        )

    async def create_notebook(
        self,
        session: Session,
        title: str,
    ) -> Notebook:
        """Create a new Notebook with the given title."""
        try:
            async with self._open_client(session) as client:
                nb = await client.notebooks.create(title)
        except Exception as exc:
            raise self._map_error(exc, session) from exc
        return _translate_notebook(nb)

    async def ask_notebook(
        self,
        session: Session,
        notebook_id: str,
        question: str,
        *,
        conversation_id: str | None = None,
        source_ids: list[str] | None = None,
    ) -> GroundedAnswer:
        """Ask a question against a Notebook and return a Grounded Answer with Citations."""
        try:
            async with self._open_client(session) as client:
                result = await client.chat.ask(
                    notebook_id,
                    question,
                    source_ids=source_ids,
                    conversation_id=conversation_id,
                )
        except Exception as exc:
            raise self._map_error(exc, session, entity="Notebook", entity_id=notebook_id) from exc

        return GroundedAnswer(
            notebook_id=notebook_id,
            question=question,
            answer=result.answer,
            citations=[_translate_citation(ref) for ref in result.references],
            conversation_id=result.conversation_id,
        )

    async def add_source(
        self,
        session: Session,
        notebook_id: str,
        descriptor: SourceDescriptor,
    ) -> Source:
        """Submit a single Source to a Notebook."""
        try:
            async with self._open_client(session) as client:
                if descriptor.kind == SourceKind.FILE:
                    if not descriptor.path:
                        raise ValidationError("FILE source descriptor requires 'path'.")
                    src = await client.sources.add_file(
                        notebook_id,
                        descriptor.path,
                        title=descriptor.title,
                        wait=False,
                    )
                elif descriptor.kind in (SourceKind.WEB_URL, SourceKind.YOUTUBE_URL):
                    if not descriptor.url:
                        raise ValidationError(f"{descriptor.kind.value} descriptor requires 'url'.")
                    src = await client.sources.add_url(
                        notebook_id,
                        descriptor.url,
                        title=descriptor.title,
                        wait=False,
                    )
                elif descriptor.kind == SourceKind.TEXT:
                    if not descriptor.title or descriptor.content is None:
                        raise ValidationError("TEXT source descriptor requires title and content.")
                    src = await client.sources.add_text(
                        notebook_id,
                        descriptor.title,
                        descriptor.content,
                        wait=False,
                    )
                else:
                    raise ValidationError(f"Unsupported source kind: {descriptor.kind}")
        except Exception as exc:
            raise self._map_error(exc, session, entity="Notebook", entity_id=notebook_id) from exc
        return _translate_source(notebook_id, src)

    async def get_source(
        self,
        session: Session,
        notebook_id: str,
        source_id: str,
    ) -> Source:
        """Fetch the current state of a Source inside a Notebook."""
        try:
            async with self._open_client(session) as client:
                src = await client.sources.get(notebook_id, source_id)
        except Exception as exc:
            raise self._map_error(exc, session, entity="Source", entity_id=source_id) from exc
        return _translate_source(notebook_id, src)

    async def delete_notebook(
        self,
        session: Session,
        notebook_id: str,
    ) -> None:
        """Delete a Notebook (CLI human-only operation)."""
        try:
            async with self._open_client(session) as client:
                await client.notebooks.delete(notebook_id)
        except Exception as exc:
            raise self._map_error(exc, session, entity="Notebook", entity_id=notebook_id) from exc

    async def delete_source(
        self,
        session: Session,
        notebook_id: str,
        source_id: str,
    ) -> None:
        """Delete a Source from a Notebook (CLI human-only operation)."""
        try:
            async with self._open_client(session) as client:
                await client.sources.delete(notebook_id, source_id)
        except Exception as exc:
            raise self._map_error(exc, session, entity="Source", entity_id=source_id) from exc

    async def start_artifact(
        self,
        session: Session,
        notebook_id: str,
        kind: ArtifactKind,
        *,
        instructions: str | None = None,
        language: str | None = None,
        source_ids: list[str] | None = None,
        options: dict[str, Any] | None = None,
    ) -> GenerationJob:
        """Start an asynchronous Studio Artifact Generation Job."""
        opts = options or {}
        try:
            async with self._open_client(session) as client:
                artifacts_api = client.artifacts
                if kind == ArtifactKind.MIND_MAP:
                    mm_result = await artifacts_api.generate_mind_map(
                        notebook_id,
                        source_ids=source_ids,
                        language=language,
                        instructions=instructions,
                    )
                    job_id = mm_result.note_id or f"mind_map-{notebook_id}"
                    return GenerationJob(
                        job_id=job_id,
                        notebook_id=notebook_id,
                        kind=ArtifactKind.MIND_MAP,
                        status=JobStatus.COMPLETED,
                        artifact=StudioArtifact(
                            id=job_id,
                            notebook_id=notebook_id,
                            kind=ArtifactKind.MIND_MAP,
                            extension=_ARTIFACT_EXTENSIONS[ArtifactKind.MIND_MAP],
                            created_at=mm_result.created_at,
                        ),
                    )

                if kind == ArtifactKind.VIDEO:
                    gen_status = await artifacts_api.generate_video(
                        notebook_id,
                        source_ids=source_ids,
                        language=language,
                        instructions=instructions,
                        video_format=_enum_member(notebooklm.VideoFormat, opts.get("format")),
                        video_style=_enum_member(notebooklm.VideoStyle, opts.get("style")),
                        style_prompt=opts.get("custom_style_prompt"),
                    )
                elif kind == ArtifactKind.AUDIO:
                    gen_status = await artifacts_api.generate_audio(
                        notebook_id,
                        source_ids=source_ids,
                        language=language,
                        instructions=instructions,
                        audio_format=_enum_member(notebooklm.AudioFormat, opts.get("format")),
                        audio_length=_enum_member(notebooklm.AudioLength, opts.get("length")),
                    )
                elif kind == ArtifactKind.REPORT:
                    report_fmt = (
                        _enum_member(notebooklm.ReportFormat, opts.get("format"))
                        or notebooklm.ReportFormat.BRIEFING_DOC
                    )
                    gen_status = await artifacts_api.generate_report(
                        notebook_id,
                        report_format=report_fmt,
                        source_ids=source_ids,
                        language=language,
                        custom_prompt=opts.get("custom_prompt"),
                        extra_instructions=instructions,
                    )
                elif kind == ArtifactKind.SLIDE_DECK:
                    gen_status = await artifacts_api.generate_slide_deck(
                        notebook_id,
                        source_ids=source_ids,
                        language=language,
                        instructions=instructions,
                        slide_format=_enum_member(notebooklm.SlideDeckFormat, opts.get("format")),
                        slide_length=_enum_member(notebooklm.SlideDeckLength, opts.get("length")),
                    )
                elif kind == ArtifactKind.INFOGRAPHIC:
                    gen_status = await artifacts_api.generate_infographic(
                        notebook_id,
                        source_ids=source_ids,
                        language=language,
                        instructions=instructions,
                        orientation=_enum_member(
                            notebooklm.InfographicOrientation, opts.get("orientation")
                        ),
                        detail_level=_enum_member(
                            notebooklm.InfographicDetail, opts.get("detail_level")
                        ),
                        style=_enum_member(notebooklm.InfographicStyle, opts.get("style")),
                    )
                elif kind == ArtifactKind.QUIZ:
                    gen_status = await artifacts_api.generate_quiz(
                        notebook_id,
                        source_ids=source_ids,
                        instructions=instructions,
                        quantity=_enum_member(notebooklm.QuizQuantity, opts.get("quantity")),
                        difficulty=_enum_member(notebooklm.QuizDifficulty, opts.get("difficulty")),
                        language=language,
                    )
                elif kind == ArtifactKind.FLASHCARDS:
                    gen_status = await artifacts_api.generate_flashcards(
                        notebook_id,
                        source_ids=source_ids,
                        instructions=instructions,
                        quantity=_enum_member(notebooklm.QuizQuantity, opts.get("quantity")),
                        difficulty=_enum_member(notebooklm.QuizDifficulty, opts.get("difficulty")),
                        language=language,
                    )
                elif kind == ArtifactKind.DATA_TABLE:
                    gen_status = await artifacts_api.generate_data_table(
                        notebook_id,
                        source_ids=source_ids,
                        language=language,
                        instructions=instructions,
                    )
                else:
                    raise ValidationError(f"Unsupported artifact kind: {kind}")
        except Exception as exc:
            raise self._map_error(exc, session, entity="Notebook", entity_id=notebook_id) from exc

        return _translate_generation_status(notebook_id, kind, gen_status)

    async def get_artifact_status(
        self,
        session: Session,
        notebook_id: str,
        job_id: str,
    ) -> GenerationJob:
        """Poll the status of a Generation Job."""
        try:
            async with self._open_client(session) as client:
                gen_status = await client.artifacts.poll_status(notebook_id, job_id)
                if gen_status.is_not_found:
                    raise NotFoundError("GenerationJob", job_id)
                art = await client.artifacts.get_or_none(notebook_id, job_id)
        except Exception as exc:
            raise self._map_error(exc, session, entity="GenerationJob", entity_id=job_id) from exc

        kind = (
            _NLM_ARTIFACT_TYPE_MAP.get(art.kind, ArtifactKind.VIDEO)
            if art is not None
            else ArtifactKind.VIDEO
        )
        title = art.title if art is not None else None
        return _translate_generation_status(notebook_id, kind, gen_status, artifact_title=title)

    async def download_artifact(
        self,
        session: Session,
        notebook_id: str,
        artifact_id: str,
        destination: Path,
    ) -> ArtifactDownloadResult:
        """Download a completed Studio Artifact to the destination path."""
        try:
            async with self._open_client(session) as client:
                art = await client.artifacts.get(notebook_id, artifact_id)
                kind = _NLM_ARTIFACT_TYPE_MAP.get(art.kind)
                if kind is None:
                    raise ValidationError(f"Unsupported artifact type '{art.kind.value}'.")

                download_fn = getattr(client.artifacts, _DOWNLOAD_METHOD_NAMES[kind])
                await download_fn(notebook_id, str(destination), artifact_id=artifact_id)
        except Exception as exc:
            raise self._map_error(
                exc, session, entity="StudioArtifact", entity_id=artifact_id
            ) from exc

        size_bytes = destination.stat().st_size if destination.exists() else 0
        return ArtifactDownloadResult(
            artifact_id=artifact_id,
            notebook_id=notebook_id,
            kind=kind,
            path=str(destination),
            size_bytes=size_bytes,
        )
