"""Narrow NotebookAdapter protocol isolating all third-party client interactions."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from nlm_agy.domain.models import (
    ArtifactDownloadResult,
    ArtifactKind,
    GenerationJob,
    GroundedAnswer,
    Notebook,
    NotebookDetail,
    Session,
    Source,
    SourceDescriptor,
)


class NotebookAdapter(Protocol):
    """Gateway protocol between nlm-agy services and a NotebookLM backend."""

    async def check_session(self, session: Session) -> bool:
        """Verify whether the given Session is accepted by NotebookLM."""
        ...

    async def list_notebooks(
        self,
        session: Session,
        query: str | None = None,
    ) -> list[Notebook]:
        """List available Notebooks, optionally filtered by title query."""
        ...

    async def get_notebook(
        self,
        session: Session,
        notebook_id: str,
    ) -> NotebookDetail:
        """Fetch detailed metadata, Sources, Studio Artifacts, and Generation Jobs."""
        ...

    async def create_notebook(
        self,
        session: Session,
        title: str,
    ) -> Notebook:
        """Create a new Notebook with the given title."""
        ...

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
        ...

    async def add_source(
        self,
        session: Session,
        notebook_id: str,
        descriptor: SourceDescriptor,
    ) -> Source:
        """Submit a single Source to a Notebook."""
        ...

    async def get_source(
        self,
        session: Session,
        notebook_id: str,
        source_id: str,
    ) -> Source:
        """Fetch the current state of a Source inside a Notebook."""
        ...

    async def delete_notebook(
        self,
        session: Session,
        notebook_id: str,
    ) -> None:
        """Delete a Notebook (CLI human-only operation)."""
        ...

    async def delete_source(
        self,
        session: Session,
        notebook_id: str,
        source_id: str,
    ) -> None:
        """Delete a Source from a Notebook (CLI human-only operation)."""
        ...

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
        ...

    async def get_artifact_status(
        self,
        session: Session,
        notebook_id: str,
        job_id: str,
    ) -> GenerationJob:
        """Poll the status of a Generation Job."""
        ...

    async def download_artifact(
        self,
        session: Session,
        notebook_id: str,
        artifact_id: str,
        destination: Path,
    ) -> ArtifactDownloadResult:
        """Download a completed Studio Artifact to the destination path."""
        ...


class BrowserLoginAdapter(Protocol):
    """Interactive browser login boundary for obtaining a NotebookLM Session."""

    async def login(
        self,
        profile: str,
        browser_profile_dir: Path,
    ) -> dict[str, Any]:
        """Launch an isolated browser in browser_profile_dir and return Playwright storage_state."""
        ...
