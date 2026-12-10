"""In-memory FakeNotebookAdapter for testing without network or notebooklm-py."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from nlm_agy.domain.errors import DomainError, NotFoundError, SessionExpiredError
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
    SourceStatus,
    StudioArtifact,
)


class FakeNotebookAdapter:
    """In-memory implementation of NotebookAdapter for deterministic Seam 1 & 2 tests."""

    def __init__(
        self,
        *,
        expired_profiles: set[str] | None = None,
        indexing_polls_by_target: dict[str, int] | None = None,
        failing_targets: dict[str, str] | None = None,
        indexing_failed_targets: set[str] | None = None,
    ) -> None:
        self.expired_profiles: set[str] = set(expired_profiles or set())
        self.indexing_polls_by_target: dict[str, int] = dict(indexing_polls_by_target or {})
        self.failing_targets: dict[str, str] = dict(failing_targets or {})
        self.indexing_failed_targets: set[str] = set(indexing_failed_targets or set())
        self._remaining_polls: dict[str, int] = {}
        self.notebooks: dict[str, Notebook] = {}
        self.sources: dict[str, dict[str, Source]] = {}
        self.artifacts: dict[str, dict[str, StudioArtifact]] = {}
        self.jobs: dict[str, dict[str, GenerationJob]] = {}
        self.artifact_bytes: dict[str, bytes] = {}
        self.start_calls: list[dict[str, Any]] = []

    def _ensure_valid_session(self, session: Session) -> None:
        if session.profile in self.expired_profiles:
            raise SessionExpiredError(session.profile)
        if session.storage_state.get("expired") is True:
            raise SessionExpiredError(session.profile)

    async def check_session(self, session: Session) -> bool:
        self._ensure_valid_session(session)
        return True

    async def list_notebooks(
        self,
        session: Session,
        query: str | None = None,
    ) -> list[Notebook]:
        self._ensure_valid_session(session)
        items = list(self.notebooks.values())
        if query:
            q = query.lower()
            items = [nb for nb in items if q in nb.title.lower()]
        return items

    async def get_notebook(
        self,
        session: Session,
        notebook_id: str,
    ) -> NotebookDetail:
        self._ensure_valid_session(session)
        nb = self.notebooks.get(notebook_id)
        if nb is None:
            raise NotFoundError("Notebook", notebook_id)
        return NotebookDetail(
            notebook=nb,
            sources=list(self.sources.get(notebook_id, {}).values()),
            artifacts=list(self.artifacts.get(notebook_id, {}).values()),
            jobs=list(self.jobs.get(notebook_id, {}).values()),
        )

    async def create_notebook(
        self,
        session: Session,
        title: str,
    ) -> Notebook:
        self._ensure_valid_session(session)
        nb_id = f"nb-{uuid4().hex[:8]}"
        now = datetime.now(UTC)
        nb = Notebook(id=nb_id, title=title, source_count=0, created_at=now, updated_at=now)
        self.notebooks[nb_id] = nb
        self.sources[nb_id] = {}
        self.artifacts[nb_id] = {}
        self.jobs[nb_id] = {}
        return nb

    async def ask_notebook(
        self,
        session: Session,
        notebook_id: str,
        question: str,
        *,
        conversation_id: str | None = None,
        source_ids: list[str] | None = None,
    ) -> GroundedAnswer:
        self._ensure_valid_session(session)
        if notebook_id not in self.notebooks:
            raise NotFoundError("Notebook", notebook_id)
        nb_sources = list(self.sources.get(notebook_id, {}).values())
        if source_ids is not None:
            allowed = set(source_ids)
            nb_sources = [s for s in nb_sources if s.id in allowed]
        citations = [
            Citation(source_id=s.id, source_title=s.title, excerpt=f"Excerpt from {s.title}")
            for s in nb_sources[:2]
        ]
        conv_id = conversation_id or f"conv-{uuid4().hex[:8]}"
        return GroundedAnswer(
            notebook_id=notebook_id,
            question=question,
            answer=f"Grounded answer for: {question}",
            citations=citations,
            conversation_id=conv_id,
        )

    async def add_source(
        self,
        session: Session,
        notebook_id: str,
        descriptor: SourceDescriptor,
    ) -> Source:
        self._ensure_valid_session(session)
        if notebook_id not in self.notebooks:
            raise NotFoundError("Notebook", notebook_id)
        target = descriptor.url or descriptor.path or descriptor.title or ""
        if target in self.failing_targets:
            raise DomainError("SOURCE_ADD_FAILED", self.failing_targets[target])

        src_id = f"src-{uuid4().hex[:8]}"
        title = descriptor.title or descriptor.path or descriptor.url or "Untitled Source"
        if target in self.indexing_failed_targets:
            status = SourceStatus.INDEXING
            self._remaining_polls[src_id] = 1
        elif target in self.indexing_polls_by_target:
            polls = self.indexing_polls_by_target[target]
            status = SourceStatus.READY if polls == 0 else SourceStatus.INDEXING
            if polls != 0:
                self._remaining_polls[src_id] = polls
        else:
            status = SourceStatus.READY

        src = Source(
            id=src_id,
            notebook_id=notebook_id,
            title=title,
            kind=descriptor.kind,
            status=status,
            url=descriptor.url,
        )
        self.sources.setdefault(notebook_id, {})[src_id] = src
        self.notebooks[notebook_id].source_count = len(self.sources[notebook_id])
        return src

    async def get_source(
        self,
        session: Session,
        notebook_id: str,
        source_id: str,
    ) -> Source:
        self._ensure_valid_session(session)
        if notebook_id not in self.notebooks:
            raise NotFoundError("Notebook", notebook_id)
        src = self.sources.get(notebook_id, {}).get(source_id)
        if src is None:
            raise NotFoundError("Source", source_id)
        if src.status == SourceStatus.INDEXING and source_id in self._remaining_polls:
            remaining = self._remaining_polls[source_id]
            target = src.url or src.title
            if target in self.indexing_failed_targets:
                src.status = SourceStatus.FAILED
                self._remaining_polls.pop(source_id, None)
            elif remaining > 0:
                remaining -= 1
                self._remaining_polls[source_id] = remaining
                if remaining == 0:
                    src.status = SourceStatus.READY
                    self._remaining_polls.pop(source_id, None)
        return src

    async def delete_notebook(
        self,
        session: Session,
        notebook_id: str,
    ) -> None:
        self._ensure_valid_session(session)
        if notebook_id not in self.notebooks:
            raise NotFoundError("Notebook", notebook_id)
        self.notebooks.pop(notebook_id, None)
        self.sources.pop(notebook_id, None)
        self.artifacts.pop(notebook_id, None)
        self.jobs.pop(notebook_id, None)

    async def delete_source(
        self,
        session: Session,
        notebook_id: str,
        source_id: str,
    ) -> None:
        self._ensure_valid_session(session)
        if notebook_id not in self.notebooks:
            raise NotFoundError("Notebook", notebook_id)
        nb_sources = self.sources.get(notebook_id, {})
        if source_id not in nb_sources:
            raise NotFoundError("Source", source_id)
        nb_sources.pop(source_id, None)
        self.notebooks[notebook_id].source_count = len(nb_sources)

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
        self._ensure_valid_session(session)
        if notebook_id not in self.notebooks:
            raise NotFoundError("Notebook", notebook_id)
        self.start_calls.append(
            {
                "notebook_id": notebook_id,
                "kind": kind,
                "instructions": instructions,
                "language": language,
                "source_ids": source_ids,
                "options": options,
            }
        )
        job_id = f"job-{uuid4().hex[:8]}"
        art_id = f"art-{uuid4().hex[:8]}"
        ext_map = {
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
        artifact = StudioArtifact(
            id=art_id,
            notebook_id=notebook_id,
            kind=kind,
            title=f"{kind.value} artifact",
            extension=ext_map.get(kind, "bin"),
            created_at=datetime.now(UTC),
        )
        job = GenerationJob(
            job_id=job_id,
            notebook_id=notebook_id,
            kind=kind,
            status=JobStatus.IN_PROGRESS,
            artifact=artifact,
        )
        self.artifacts.setdefault(notebook_id, {})[art_id] = artifact
        self.jobs.setdefault(notebook_id, {})[job_id] = job
        self.artifact_bytes[art_id] = b"fake-artifact-content"
        return job

    async def get_artifact_status(
        self,
        session: Session,
        notebook_id: str,
        job_id: str,
    ) -> GenerationJob:
        self._ensure_valid_session(session)
        if notebook_id not in self.notebooks:
            raise NotFoundError("Notebook", notebook_id)
        job = self.jobs.get(notebook_id, {}).get(job_id)
        if job is None:
            raise NotFoundError("GenerationJob", job_id)
        return job

    async def download_artifact(
        self,
        session: Session,
        notebook_id: str,
        artifact_id: str,
        destination: Path,
    ) -> ArtifactDownloadResult:
        self._ensure_valid_session(session)
        if notebook_id not in self.notebooks:
            raise NotFoundError("Notebook", notebook_id)
        artifact = self.artifacts.get(notebook_id, {}).get(artifact_id)
        if artifact is None:
            raise NotFoundError("StudioArtifact", artifact_id)
        content = self.artifact_bytes.get(artifact_id, b"fake-artifact-content")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        return ArtifactDownloadResult(
            artifact_id=artifact.id,
            notebook_id=notebook_id,
            kind=artifact.kind,
            path=str(destination.resolve()),
            size_bytes=len(content),
        )


class FakeBrowserLoginAdapter:
    """In-memory fake BrowserLoginAdapter for deterministic CLI login tests."""

    def __init__(
        self,
        *,
        storage_state: dict[str, Any] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.storage_state: dict[str, Any] = (
            storage_state
            if storage_state is not None
            else {"cookies": [{"name": "SID", "value": "fake-session-cookie"}]}
        )
        self.error = error
        self.calls: list[tuple[str, Path]] = []

    async def login(
        self,
        profile: str,
        browser_profile_dir: Path,
    ) -> dict[str, Any]:
        self.calls.append((profile, browser_profile_dir))
        if self.error is not None:
            raise self.error
        return dict(self.storage_state)
