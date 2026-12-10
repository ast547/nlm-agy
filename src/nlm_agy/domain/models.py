"""Core domain models for nlm-agy, adhering to GLOSSARY.md."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class VideoFormat(StrEnum):
    """Supported formats for video Studio Artifacts."""

    EXPLAINER = "explainer"
    BRIEF = "brief"
    CINEMATIC = "cinematic"
    SHORT = "short"


class VideoStyle(StrEnum):
    """Supported visual styles for video Studio Artifacts."""

    AUTO_SELECT = "auto_select"
    CLASSIC = "classic"
    WHITEBOARD = "whiteboard"
    HERITAGE = "heritage"
    PAPER_CRAFT = "paper_craft"
    WATERCOLOR = "watercolor"
    ANIME = "anime"
    RETRO_PRINT = "retro_print"
    KAWAII = "kawaii"
    CUSTOM = "custom"


class VideoOptions(BaseModel):
    """Typed options for video («видеопересказ») Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")

    format: VideoFormat | None = None
    style: VideoStyle | None = None
    custom_style_prompt: str | None = None

    @model_validator(mode="after")
    def _validate_custom_style(self) -> VideoOptions:
        if self.style == VideoStyle.CUSTOM:
            if not self.custom_style_prompt or not self.custom_style_prompt.strip():
                raise ValueError("custom_style_prompt must be non-empty when style='custom'.")
        elif self.custom_style_prompt is not None:
            raise ValueError("custom_style_prompt is only allowed when style='custom'.")
        return self


class AudioFormat(StrEnum):
    """Supported formats for audio Studio Artifacts."""

    DEEP_DIVE = "deep_dive"
    BRIEF = "brief"
    CRITIQUE = "critique"
    DEBATE = "debate"


class AudioLength(StrEnum):
    """Supported lengths for audio Studio Artifacts."""

    SHORT = "short"
    DEFAULT = "default"
    LONG = "long"


class AudioOptions(BaseModel):
    """Typed options for audio Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")

    format: AudioFormat | None = None
    length: AudioLength | None = None


class ReportFormat(StrEnum):
    """Supported template formats for report Studio Artifacts."""

    BRIEFING_DOC = "briefing_doc"
    STUDY_GUIDE = "study_guide"
    BLOG_POST = "blog_post"
    CONCEPT_EXPLANATION = "concept_explanation"
    CUSTOM = "custom"


class ReportOptions(BaseModel):
    """Typed options for report Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")

    format: ReportFormat | None = None
    custom_prompt: str | None = None

    @model_validator(mode="after")
    def _validate_custom_prompt(self) -> ReportOptions:
        if self.custom_prompt is not None and not self.custom_prompt.strip():
            raise ValueError("custom_prompt must not be empty when provided.")
        return self


class SlideDeckFormat(StrEnum):
    """Supported formats for slide_deck Studio Artifacts."""

    DETAILED_DECK = "detailed_deck"
    PRESENTER_SLIDES = "presenter_slides"


class SlideDeckLength(StrEnum):
    """Supported lengths for slide_deck Studio Artifacts."""

    DEFAULT = "default"
    SHORT = "short"


class SlideDeckOptions(BaseModel):
    """Typed options for slide_deck Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")

    format: SlideDeckFormat | None = None
    length: SlideDeckLength | None = None


class InfographicOrientation(StrEnum):
    """Supported orientations for infographic Studio Artifacts."""

    LANDSCAPE = "landscape"
    PORTRAIT = "portrait"
    SQUARE = "square"


class InfographicDetail(StrEnum):
    """Supported detail levels for infographic Studio Artifacts."""

    CONCISE = "concise"
    STANDARD = "standard"
    DETAILED = "detailed"


class InfographicStyle(StrEnum):
    """Supported visual styles for infographic Studio Artifacts."""

    AUTO_SELECT = "auto_select"
    SKETCH_NOTE = "sketch_note"
    PROFESSIONAL = "professional"
    BENTO_GRID = "bento_grid"
    EDITORIAL = "editorial"
    INSTRUCTIONAL = "instructional"
    BRICKS = "bricks"
    CLAY = "clay"
    ANIME = "anime"
    KAWAII = "kawaii"
    SCIENTIFIC = "scientific"


class InfographicOptions(BaseModel):
    """Typed options for infographic Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")

    orientation: InfographicOrientation | None = None
    detail_level: InfographicDetail | None = None
    style: InfographicStyle | None = None


class QuizQuantity(StrEnum):
    """Supported quantities for quiz and flashcards Studio Artifacts."""

    FEWER = "fewer"
    STANDARD = "standard"
    MORE = "more"


class QuizDifficulty(StrEnum):
    """Supported difficulty levels for quiz and flashcards Studio Artifacts."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class QuizOptions(BaseModel):
    """Typed options for quiz Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")

    quantity: QuizQuantity | None = None
    difficulty: QuizDifficulty | None = None


class FlashcardsOptions(BaseModel):
    """Typed options for flashcards Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")

    quantity: QuizQuantity | None = None
    difficulty: QuizDifficulty | None = None


class MindMapOptions(BaseModel):
    """Typed options for mind_map Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")


class DataTableOptions(BaseModel):
    """Typed options for data_table Studio Artifacts."""

    model_config = ConfigDict(extra="forbid")


ARTIFACT_OPTION_MODELS: dict[ArtifactKind, type[BaseModel]] = {
    ArtifactKind.VIDEO: VideoOptions,
    ArtifactKind.AUDIO: AudioOptions,
    ArtifactKind.REPORT: ReportOptions,
    ArtifactKind.MIND_MAP: MindMapOptions,
    ArtifactKind.SLIDE_DECK: SlideDeckOptions,
    ArtifactKind.INFOGRAPHIC: InfographicOptions,
    ArtifactKind.QUIZ: QuizOptions,
    ArtifactKind.FLASHCARDS: FlashcardsOptions,
    ArtifactKind.DATA_TABLE: DataTableOptions,
}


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
    kind: ArtifactKind | None = None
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
