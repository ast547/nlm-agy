"""Core domain models for nlm-agy, adhering to GLOSSARY.md."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class SessionState(StrEnum):
    """Readiness state of a Profile's Session."""

    VALID = "valid"
    MISSING = "missing"
    EXPIRED = "expired"


class Profile(BaseModel):
    """Named local configuration slot storing an isolated Session for a Google account."""

    name: str
    config_dir: str
    has_session: bool = False


class Session(BaseModel):
    """Authorized Google user state inside a Profile granting access to Notebooks."""

    profile: str
    storage_state: dict[str, Any] = Field(default_factory=dict, repr=False)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SessionStatusReport(BaseModel):
    """Public, secret-free readiness report for an active Profile's Session."""

    profile: str
    state: SessionState
    ready: bool
    message: str
    remediation: str | None = None
    updated_at: datetime | None = None


class SourceKind(StrEnum):
    """Supported Source input types."""

    FILE = "file"
    WEB_URL = "web_url"
    YOUTUBE_URL = "youtube_url"
    TEXT = "text"


class SourceStatus(StrEnum):
    """Indexing status of a Source inside a Notebook."""

    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class SourceDescriptor(BaseModel):
    """Typed descriptor for adding a Source to a Notebook."""

    kind: SourceKind
    path: str | None = None
    url: str | None = None
    title: str | None = None
    content: str | None = None


class Source(BaseModel):
    """Primary knowledge Source uploaded into a Notebook."""

    id: str
    notebook_id: str
    title: str
    kind: SourceKind
    status: SourceStatus = SourceStatus.READY
    url: str | None = None


class Citation(BaseModel):
    """Reference inside a Grounded Answer pointing to a specific Source and text passage."""

    source_id: str
    source_title: str | None = None
    excerpt: str = ""
    start_index: int | None = None
    end_index: int | None = None


class GroundedAnswer(BaseModel):
    """NotebookLM answer grounded exclusively in a Notebook's Sources with Citations."""

    notebook_id: str
    question: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    conversation_id: str | None = None


class ArtifactKind(StrEnum):
    """All 9 supported Studio Artifact kinds."""

    VIDEO = "video"
    AUDIO = "audio"
    REPORT = "report"
    MIND_MAP = "mind_map"
    SLIDE_DECK = "slide_deck"
    INFOGRAPHIC = "infographic"
    QUIZ = "quiz"
    FLASHCARDS = "flashcards"
    DATA_TABLE = "data_table"


class JobStatus(StrEnum):
    """Lifecycle status of an asynchronous Generation Job."""

    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class StudioArtifact(BaseModel):
    """Derived material synthesized by NotebookLM from a Notebook's Sources."""

    id: str
    notebook_id: str
    kind: ArtifactKind
    title: str | None = None
    extension: str = "bin"
    created_at: datetime | None = None


class GenerationJob(BaseModel):
    """Asynchronous task creating a Studio Artifact in NotebookLM."""

    job_id: str
    notebook_id: str
    kind: ArtifactKind
    status: JobStatus = JobStatus.IN_PROGRESS
    artifact: StudioArtifact | None = None
    error: str | None = None


class ArtifactDownloadResult(BaseModel):
    """Result of downloading a completed Studio Artifact to the local workspace."""

    artifact_id: str
    notebook_id: str
    kind: ArtifactKind
    path: str
    size_bytes: int


class Notebook(BaseModel):
    """Remote thematic Notebook in Google NotebookLM."""

    id: str
    title: str
    source_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class NotebookDetail(BaseModel):
    """Detailed view of a Notebook with its Sources, Studio Artifacts, and Generation Jobs."""

    notebook: Notebook
    sources: list[Source] = Field(default_factory=list)
    artifacts: list[StudioArtifact] = Field(default_factory=list)
    jobs: list[GenerationJob] = Field(default_factory=list)
