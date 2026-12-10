"""Seam 3 contract tests for NotebooklmPyAdapter against a stubbed NotebookLMClient."""

from __future__ import annotations

import builtins
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import notebooklm
import pytest
from notebooklm.types import (
    Artifact as NlmArtifact,
)
from notebooklm.types import (
    AskResult as NlmAskResult,
)
from notebooklm.types import (
    ChatReference as NlmChatReference,
)
from notebooklm.types import (
    GenerationStatus as NlmGenerationStatus,
)
from notebooklm.types import (
    MindMapResult as NlmMindMapResult,
)
from notebooklm.types import (
    Notebook as NlmNotebook,
)
from notebooklm.types import (
    Source as NlmSource,
)

from nlm_agy.adapters.notebooklm_py import NotebooklmPyAdapter
from nlm_agy.domain.errors import NotFoundError, SessionExpiredError
from nlm_agy.domain.models import (
    ArtifactKind,
    JobStatus,
    Session,
    SourceDescriptor,
    SourceKind,
    SourceStatus,
)


class _StubNotebooksAPI:
    def __init__(
        self,
        *,
        notebooks: list[NlmNotebook] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._notebooks = {n.id: n for n in (notebooks or [])}
        self._error = error
        self.deleted: list[str] = []

    async def list(self) -> list[NlmNotebook]:
        if self._error is not None:
            raise self._error
        return list(self._notebooks.values())

    async def get(self, notebook_id: str) -> NlmNotebook:
        if self._error is not None:
            raise self._error
        if notebook_id not in self._notebooks:
            raise notebooklm.NotebookNotFoundError(notebook_id)
        return self._notebooks[notebook_id]

    async def create(self, title: str) -> NlmNotebook:
        if self._error is not None:
            raise self._error
        nb = NlmNotebook(id="nb-created", title=title, sources_count=0)
        self._notebooks[nb.id] = nb
        return nb

    async def delete(self, notebook_id: str) -> None:
        if self._error is not None:
            raise self._error
        if notebook_id not in self._notebooks:
            raise notebooklm.NotebookNotFoundError(notebook_id)
        self.deleted.append(notebook_id)


class _StubSourcesAPI:
    def __init__(self, sources: list[NlmSource] | None = None) -> None:
        self._sources = {s.id: s for s in (sources or [])}
        self.deleted: list[tuple[str, str]] = []
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list(self, notebook_id: str) -> list[NlmSource]:
        return list(self._sources.values())

    async def get(self, notebook_id: str, source_id: str) -> NlmSource:
        if source_id not in self._sources:
            raise notebooklm.SourceNotFoundError(source_id)
        return self._sources[source_id]

    async def add_file(
        self,
        notebook_id: str,
        file_path: str | Path,
        mime_type: str | None = None,
        *,
        wait: bool = False,
        wait_timeout: float = 120.0,
        title: str | None = None,
        on_progress: Any = None,
    ) -> NlmSource:
        self.calls.append(("add_file", {"file_path": str(file_path), "title": title, "wait": wait}))
        src = NlmSource(
            id="src-file",
            title=title or Path(file_path).name,
            _type_code=3,
            status=notebooklm.SourceStatus.PROCESSING,
        )
        self._sources[src.id] = src
        return src

    async def add_url(
        self,
        notebook_id: str,
        url: str,
        *,
        wait: bool = False,
        wait_timeout: float = 120.0,
        title: str | None = None,
    ) -> NlmSource:
        self.calls.append(("add_url", {"url": url, "title": title, "wait": wait}))
        code = 9 if "youtube.com" in url else 5
        src = NlmSource(
            id=f"src-url-{code}",
            title=title or url,
            url=url,
            _type_code=code,
            status=notebooklm.SourceStatus.READY,
        )
        self._sources[src.id] = src
        return src

    async def add_text(
        self,
        notebook_id: str,
        title: str,
        content: str,
        *,
        wait: bool = False,
        wait_timeout: float = 120.0,
        idempotent: bool = False,
    ) -> NlmSource:
        self.calls.append(("add_text", {"title": title, "content": content, "wait": wait}))
        src = NlmSource(
            id="src-text",
            title=title,
            _type_code=4,
            status=notebooklm.SourceStatus.ERROR,
        )
        self._sources[src.id] = src
        return src

    async def delete(self, notebook_id: str, source_id: str) -> None:
        if source_id not in self._sources:
            raise notebooklm.SourceNotFoundError(source_id)
        self.deleted.append((notebook_id, source_id))


class _StubChatAPI:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def ask(
        self,
        notebook_id: str,
        question: str,
        source_ids: builtins.list[str] | None = None,
        conversation_id: str | None = None,
    ) -> NlmAskResult:
        self.calls.append(
            {
                "notebook_id": notebook_id,
                "question": question,
                "source_ids": source_ids,
                "conversation_id": conversation_id,
            }
        )
        return NlmAskResult(
            answer="Grounded reply [1]",
            conversation_id=conversation_id or "conv-new",
            turn_number=1,
            is_follow_up=conversation_id is not None,
            references=[
                NlmChatReference(
                    source_id="src-1",
                    citation_number=1,
                    cited_text="Exact passage",
                    start_char=10,
                    end_char=23,
                )
            ],
        )


class _StubArtifactsAPI:
    def __init__(
        self,
        artifacts: list[NlmArtifact] | None = None,
        statuses: dict[str, NlmGenerationStatus] | None = None,
    ) -> None:
        self._artifacts = {a.id: a for a in (artifacts or [])}
        self._statuses = dict(statuses or {})
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list(self, notebook_id: str) -> builtins.list[NlmArtifact]:
        return list(self._artifacts.values())

    async def get(self, notebook_id: str, artifact_id: str) -> NlmArtifact:
        if artifact_id not in self._artifacts:
            raise notebooklm.ArtifactNotFoundError(artifact_id)
        return self._artifacts[artifact_id]

    async def get_or_none(self, notebook_id: str, artifact_id: str) -> NlmArtifact | None:
        return self._artifacts.get(artifact_id)

    async def poll_status(self, notebook_id: str, task_id: str) -> NlmGenerationStatus:
        return self._statuses.get(
            task_id,
            NlmGenerationStatus(task_id=task_id, status=notebooklm.GenerationState.NOT_FOUND),
        )

    async def generate_video(
        self,
        notebook_id: str,
        source_ids: builtins.list[str] | None = None,
        language: str | None = "en",
        instructions: str | None = None,
        video_format: notebooklm.VideoFormat | None = None,
        video_style: notebooklm.VideoStyle | None = None,
        style_prompt: str | None = None,
        *,
        later: bool = False,
    ) -> NlmGenerationStatus:
        self.calls.append(
            (
                "generate_video",
                {
                    "notebook_id": notebook_id,
                    "source_ids": source_ids,
                    "language": language,
                    "instructions": instructions,
                    "video_format": video_format,
                    "video_style": video_style,
                    "style_prompt": style_prompt,
                },
            )
        )
        return NlmGenerationStatus(
            task_id="job-video", status=notebooklm.GenerationState.IN_PROGRESS
        )

    async def generate_audio(
        self,
        notebook_id: str,
        source_ids: builtins.list[str] | None = None,
        language: str | None = "en",
        instructions: str | None = None,
        audio_format: notebooklm.AudioFormat | None = None,
        audio_length: notebooklm.AudioLength | None = None,
        *,
        later: bool = False,
    ) -> NlmGenerationStatus:
        self.calls.append(
            (
                "generate_audio",
                {"audio_format": audio_format, "audio_length": audio_length, "language": language},
            )
        )
        return NlmGenerationStatus(
            task_id="job-audio", status=notebooklm.GenerationState.IN_PROGRESS
        )

    async def generate_report(
        self,
        notebook_id: str,
        report_format: notebooklm.ReportFormat = notebooklm.ReportFormat.BRIEFING_DOC,
        source_ids: builtins.list[str] | None = None,
        language: str | None = "en",
        custom_prompt: str | None = None,
        extra_instructions: str | None = None,
        *,
        later: bool = False,
    ) -> NlmGenerationStatus:
        self.calls.append(
            (
                "generate_report",
                {
                    "report_format": report_format,
                    "custom_prompt": custom_prompt,
                    "extra_instructions": extra_instructions,
                },
            )
        )
        return NlmGenerationStatus(
            task_id="job-report", status=notebooklm.GenerationState.IN_PROGRESS
        )

    async def generate_mind_map(
        self,
        notebook_id: str,
        source_ids: builtins.list[str] | None = None,
        language: str | None = "en",
        instructions: str | None = None,
    ) -> NlmMindMapResult:
        self.calls.append(
            ("generate_mind_map", {"language": language, "instructions": instructions})
        )
        return NlmMindMapResult(mind_map={"nodes": []}, note_id="job-mindmap")

    async def generate_slide_deck(
        self,
        notebook_id: str,
        source_ids: builtins.list[str] | None = None,
        language: str | None = "en",
        instructions: str | None = None,
        slide_format: notebooklm.SlideDeckFormat | None = None,
        slide_length: notebooklm.SlideDeckLength | None = None,
        *,
        later: bool = False,
    ) -> NlmGenerationStatus:
        self.calls.append(
            ("generate_slide_deck", {"slide_format": slide_format, "slide_length": slide_length})
        )
        return NlmGenerationStatus(
            task_id="job-slides", status=notebooklm.GenerationState.IN_PROGRESS
        )

    async def generate_infographic(
        self,
        notebook_id: str,
        source_ids: builtins.list[str] | None = None,
        language: str | None = "en",
        instructions: str | None = None,
        orientation: notebooklm.InfographicOrientation | None = None,
        detail_level: notebooklm.InfographicDetail | None = None,
        style: notebooklm.InfographicStyle | None = None,
        *,
        later: bool = False,
    ) -> NlmGenerationStatus:
        self.calls.append(
            (
                "generate_infographic",
                {"orientation": orientation, "detail_level": detail_level, "style": style},
            )
        )
        return NlmGenerationStatus(
            task_id="job-info", status=notebooklm.GenerationState.IN_PROGRESS
        )

    async def generate_quiz(
        self,
        notebook_id: str,
        source_ids: builtins.list[str] | None = None,
        instructions: str | None = None,
        quantity: notebooklm.QuizQuantity | None = None,
        difficulty: notebooklm.QuizDifficulty | None = None,
        *,
        later: bool = False,
        language: str | None = None,
    ) -> NlmGenerationStatus:
        self.calls.append(("generate_quiz", {"quantity": quantity, "difficulty": difficulty}))
        return NlmGenerationStatus(
            task_id="job-quiz", status=notebooklm.GenerationState.IN_PROGRESS
        )

    async def generate_flashcards(
        self,
        notebook_id: str,
        source_ids: builtins.list[str] | None = None,
        instructions: str | None = None,
        quantity: notebooklm.QuizQuantity | None = None,
        difficulty: notebooklm.QuizDifficulty | None = None,
        *,
        later: bool = False,
        language: str | None = None,
    ) -> NlmGenerationStatus:
        self.calls.append(("generate_flashcards", {"quantity": quantity, "difficulty": difficulty}))
        return NlmGenerationStatus(
            task_id="job-cards", status=notebooklm.GenerationState.IN_PROGRESS
        )

    async def generate_data_table(
        self,
        notebook_id: str,
        source_ids: builtins.list[str] | None = None,
        language: str | None = "en",
        instructions: str | None = None,
    ) -> NlmGenerationStatus:
        self.calls.append(
            ("generate_data_table", {"language": language, "instructions": instructions})
        )
        return NlmGenerationStatus(
            task_id="job-table", status=notebooklm.GenerationState.IN_PROGRESS
        )

    async def download_video(
        self,
        notebook_id: str,
        output_path: str,
        artifact_id: str | None = None,
    ) -> str:
        self.calls.append(
            ("download_video", {"output_path": output_path, "artifact_id": artifact_id})
        )
        Path(output_path).write_bytes(b"fake-mp4-data")
        return output_path


class _StubClient:
    def __init__(
        self,
        *,
        notebooks: _StubNotebooksAPI | None = None,
        sources: _StubSourcesAPI | None = None,
        chat: _StubChatAPI | None = None,
        artifacts: _StubArtifactsAPI | None = None,
    ) -> None:
        self.notebooks = notebooks or _StubNotebooksAPI()
        self.sources = sources or _StubSourcesAPI()
        self.chat = chat or _StubChatAPI()
        self.artifacts = artifacts or _StubArtifactsAPI()


def _make_factory(client: _StubClient) -> Any:
    @asynccontextmanager
    async def _factory(_session: Session) -> Any:
        yield client

    return _factory


def _sample_session(profile: str = "work") -> Session:
    return Session(
        profile=profile,
        storage_state={"cookies": [{"name": "SID", "value": "abc", "domain": ".google.com"}]},
    )


async def test_check_session_and_list_notebooks() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    nlm_notebooks = [
        NlmNotebook(
            id="nb-1",
            title="Alpha Research",
            created_at=now,
            sources_count=3,
            modified_at=now,
        ),
        NlmNotebook(
            id="nb-2",
            title="Beta Notes",
            created_at=now,
            sources_count=1,
            modified_at=now,
        ),
    ]
    adapter = NotebooklmPyAdapter(
        client_factory=_make_factory(
            _StubClient(notebooks=_StubNotebooksAPI(notebooks=nlm_notebooks))
        )
    )
    session = _sample_session()

    assert await adapter.check_session(session) is True

    all_nbs = await adapter.list_notebooks(session)
    assert [n.id for n in all_nbs] == ["nb-1", "nb-2"]
    assert all_nbs[0].source_count == 3
    assert all_nbs[0].updated_at == now

    filtered = await adapter.list_notebooks(session, query="alpha")
    assert [n.id for n in filtered] == ["nb-1"]


async def test_auth_error_maps_to_session_expired_with_profile_remediation() -> None:
    adapter = NotebooklmPyAdapter(
        client_factory=_make_factory(
            _StubClient(notebooks=_StubNotebooksAPI(error=notebooklm.AuthError("expired")))
        )
    )
    session = _sample_session(profile="research")

    assert await adapter.check_session(session) is False

    with pytest.raises(SessionExpiredError) as exc_info:
        await adapter.list_notebooks(session)
    assert exc_info.value.code == "SESSION_EXPIRED"
    assert "nlm-agy login --profile research" in (exc_info.value.remediation or "")


async def test_missing_cookies_in_storage_state_maps_to_session_expired() -> None:
    adapter = NotebooklmPyAdapter()
    bad_session = Session(profile="work", storage_state={"cookies": []})

    assert await adapter.check_session(bad_session) is False

    with pytest.raises(SessionExpiredError) as exc_info:
        await adapter.list_notebooks(bad_session)
    assert exc_info.value.code == "SESSION_EXPIRED"
    assert "nlm-agy login --profile work" in (exc_info.value.remediation or "")


async def test_create_get_ask_and_delete_notebook_and_source() -> None:
    now = datetime(2026, 2, 1, tzinfo=UTC)
    nb = NlmNotebook(id="nb-1", title="Research", created_at=now, sources_count=2, modified_at=now)
    sources = [
        NlmSource(
            id="src-1",
            title="Paper PDF",
            _type_code=3,
            status=notebooklm.SourceStatus.READY,
        ),
        NlmSource(
            id="src-2",
            title="Video Talk",
            url="https://youtube.com/watch?v=123",
            _type_code=9,
            status=notebooklm.SourceStatus.PROCESSING,
        ),
    ]
    artifacts = [
        NlmArtifact(
            id="art-1",
            title="Overview Video",
            _artifact_type=3,
            status=3,
            created_at=now,
        )
    ]
    notebooks_api = _StubNotebooksAPI(notebooks=[nb])
    sources_api = _StubSourcesAPI(sources=sources)
    chat_api = _StubChatAPI()
    artifacts_api = _StubArtifactsAPI(artifacts=artifacts)
    adapter = NotebooklmPyAdapter(
        client_factory=_make_factory(
            _StubClient(
                notebooks=notebooks_api,
                sources=sources_api,
                chat=chat_api,
                artifacts=artifacts_api,
            )
        )
    )
    session = _sample_session()

    created = await adapter.create_notebook(session, "New Notebook")
    assert created.id == "nb-created"
    assert created.title == "New Notebook"

    detail = await adapter.get_notebook(session, "nb-1")
    assert detail.notebook.id == "nb-1"
    assert [(s.id, s.kind, s.status) for s in detail.sources] == [
        ("src-1", SourceKind.FILE, SourceStatus.READY),
        ("src-2", SourceKind.YOUTUBE_URL, SourceStatus.INDEXING),
    ]
    assert len(detail.artifacts) == 1
    assert detail.artifacts[0].kind == ArtifactKind.VIDEO
    assert detail.artifacts[0].extension == "mp4"
    assert detail.jobs[0].status == JobStatus.COMPLETED

    answer = await adapter.ask_notebook(
        session,
        "nb-1",
        "What is the thesis?",
        conversation_id="conv-7",
        source_ids=["src-1"],
    )
    assert answer.answer == "Grounded reply [1]"
    assert answer.conversation_id == "conv-7"
    assert len(answer.citations) == 1
    assert answer.citations[0].source_id == "src-1"
    assert answer.citations[0].excerpt == "Exact passage"
    assert answer.citations[0].start_index == 10
    assert answer.citations[0].end_index == 23
    assert chat_api.calls[0]["source_ids"] == ["src-1"]

    await adapter.delete_source(session, "nb-1", "src-1")
    assert sources_api.deleted == [("nb-1", "src-1")]

    await adapter.delete_notebook(session, "nb-1")
    assert notebooks_api.deleted == ["nb-1"]

    with pytest.raises(NotFoundError) as exc_info:
        await adapter.get_notebook(session, "missing-nb")
    assert exc_info.value.code == "NOT_FOUND"


async def test_add_source_and_get_source_for_all_kinds(tmp_path: Path) -> None:
    sample_file = tmp_path / "notes.md"
    sample_file.write_text("# Notes", encoding="utf-8")

    sources_api = _StubSourcesAPI()
    adapter = NotebooklmPyAdapter(client_factory=_make_factory(_StubClient(sources=sources_api)))
    session = _sample_session()

    s_file = await adapter.add_source(
        session,
        "nb-1",
        SourceDescriptor(kind=SourceKind.FILE, path=str(sample_file), title="My Notes"),
    )
    assert s_file.kind == SourceKind.FILE
    assert s_file.status == SourceStatus.INDEXING

    s_web = await adapter.add_source(
        session,
        "nb-1",
        SourceDescriptor(kind=SourceKind.WEB_URL, url="https://example.com/article"),
    )
    assert s_web.kind == SourceKind.WEB_URL
    assert s_web.status == SourceStatus.READY

    s_yt = await adapter.add_source(
        session,
        "nb-1",
        SourceDescriptor(kind=SourceKind.YOUTUBE_URL, url="https://youtube.com/watch?v=xyz"),
    )
    assert s_yt.kind == SourceKind.YOUTUBE_URL
    assert s_yt.status == SourceStatus.READY

    s_text = await adapter.add_source(
        session,
        "nb-1",
        SourceDescriptor(kind=SourceKind.TEXT, title="Inline Note", content="Hello world"),
    )
    assert s_text.kind == SourceKind.TEXT
    assert s_text.status == SourceStatus.FAILED

    fetched = await adapter.get_source(session, "nb-1", s_file.id)
    assert fetched.id == "src-file"
    assert fetched.status == SourceStatus.INDEXING
    assert all(call[1]["wait"] is False for call in sources_api.calls)


async def test_start_artifact_all_9_kinds_status_and_download(tmp_path: Path) -> None:
    video_artifact = NlmArtifact(id="job-video", title="Video", _artifact_type=3, status=3)
    artifacts_api = _StubArtifactsAPI(
        artifacts=[video_artifact],
        statuses={
            "job-video": NlmGenerationStatus(
                task_id="job-video",
                status=notebooklm.GenerationState.COMPLETED,
            ),
            "job-in-progress": NlmGenerationStatus(
                task_id="job-in-progress",
                status=notebooklm.GenerationState.IN_PROGRESS,
            ),
            "job-failed": NlmGenerationStatus(
                task_id="job-failed",
                status=notebooklm.GenerationState.FAILED,
                error="Quota exceeded",
            ),
        },
    )
    adapter = NotebooklmPyAdapter(
        client_factory=_make_factory(_StubClient(artifacts=artifacts_api))
    )
    session = _sample_session()

    job_video = await adapter.start_artifact(
        session,
        "nb-1",
        ArtifactKind.VIDEO,
        instructions="Focus on architecture",
        language="ru",
        source_ids=["src-1"],
        options={
            "format": "explainer",
            "style": "custom",
            "custom_style_prompt": "Cyberpunk blueprint",
        },
    )
    assert job_video.job_id == "job-video"
    assert job_video.status == JobStatus.IN_PROGRESS

    await adapter.start_artifact(
        session,
        "nb-1",
        ArtifactKind.AUDIO,
        language="ru",
        options={"format": "deep_dive", "length": "long"},
    )
    await adapter.start_artifact(
        session,
        "nb-1",
        ArtifactKind.REPORT,
        instructions="Keep it crisp",
        options={"format": "study_guide", "custom_prompt": "Include glossary"},
    )
    job_mm = await adapter.start_artifact(session, "nb-1", ArtifactKind.MIND_MAP)
    assert job_mm.status == JobStatus.COMPLETED
    assert job_mm.artifact is not None
    assert job_mm.artifact.kind == ArtifactKind.MIND_MAP

    await adapter.start_artifact(
        session,
        "nb-1",
        ArtifactKind.SLIDE_DECK,
        options={"format": "presenter_slides", "length": "short"},
    )
    await adapter.start_artifact(
        session,
        "nb-1",
        ArtifactKind.INFOGRAPHIC,
        options={"orientation": "landscape", "detail_level": "detailed", "style": "bento_grid"},
    )
    await adapter.start_artifact(
        session,
        "nb-1",
        ArtifactKind.QUIZ,
        options={"quantity": "more", "difficulty": "hard"},
    )
    await adapter.start_artifact(
        session,
        "nb-1",
        ArtifactKind.FLASHCARDS,
        options={"quantity": "fewer", "difficulty": "easy"},
    )
    await adapter.start_artifact(session, "nb-1", ArtifactKind.DATA_TABLE)

    calls_by_name = dict(artifacts_api.calls)
    assert calls_by_name["generate_video"]["video_format"] == notebooklm.VideoFormat.EXPLAINER
    assert calls_by_name["generate_video"]["video_style"] == notebooklm.VideoStyle.CUSTOM
    assert calls_by_name["generate_video"]["style_prompt"] == "Cyberpunk blueprint"
    assert calls_by_name["generate_video"]["language"] == "ru"
    assert calls_by_name["generate_audio"]["audio_format"] == notebooklm.AudioFormat.DEEP_DIVE
    assert calls_by_name["generate_audio"]["audio_length"] == notebooklm.AudioLength.LONG
    assert calls_by_name["generate_report"]["report_format"] == notebooklm.ReportFormat.STUDY_GUIDE
    assert calls_by_name["generate_report"]["extra_instructions"] == "Keep it crisp"
    assert (
        calls_by_name["generate_slide_deck"]["slide_format"]
        == notebooklm.SlideDeckFormat.PRESENTER_SLIDES
    )
    assert calls_by_name["generate_infographic"]["style"] == notebooklm.InfographicStyle.BENTO_GRID
    assert calls_by_name["generate_quiz"]["difficulty"] == notebooklm.QuizDifficulty.HARD
    assert calls_by_name["generate_flashcards"]["quantity"] == notebooklm.QuizQuantity.FEWER

    completed_status = await adapter.get_artifact_status(session, "nb-1", "job-video")
    assert completed_status.status == JobStatus.COMPLETED
    assert completed_status.kind == ArtifactKind.VIDEO
    assert completed_status.artifact is not None
    assert completed_status.artifact.extension == "mp4"

    in_progress_status = await adapter.get_artifact_status(session, "nb-1", "job-in-progress")
    assert in_progress_status.status == JobStatus.IN_PROGRESS
    assert in_progress_status.kind is None
    assert in_progress_status.artifact is None

    failed_status = await adapter.get_artifact_status(session, "nb-1", "job-failed")
    assert failed_status.status == JobStatus.FAILED
    assert failed_status.kind is None
    assert failed_status.error == "Quota exceeded"

    with pytest.raises(NotFoundError):
        await adapter.get_artifact_status(session, "nb-1", "job-unknown")

    dest = tmp_path / "out.mp4"
    dl = await adapter.download_artifact(session, "nb-1", "job-video", dest)
    assert dl.artifact_id == "job-video"
    assert dl.kind == ArtifactKind.VIDEO
    assert dl.path == str(dest)
    assert dl.size_bytes == len(b"fake-mp4-data")
