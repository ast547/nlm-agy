"""Notebook discovery, creation, and Grounded Answer Q&A service."""

from __future__ import annotations

from nlm_agy.domain.errors import ValidationError
from nlm_agy.domain.models import GroundedAnswer, Notebook, NotebookDetail
from nlm_agy.services.context import AppContext


class NotebookService:
    """Service layer for Notebook browsing, creation, and grounded Q&A."""

    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def list_notebooks(
        self,
        *,
        query: str | None = None,
        limit: int | None = None,
        profile: str | None = None,
    ) -> list[Notebook]:
        """List available Notebooks, optionally filtered by title query and bounded by limit."""
        if limit is not None and limit < 1:
            raise ValidationError("limit must be at least 1", details={"limit": limit})
        session = self._ctx.load_active_session(profile)
        notebooks = await self._ctx.adapter.list_notebooks(session, query=query)
        if limit is not None:
            return notebooks[:limit]
        return notebooks

    async def get_notebook(
        self,
        notebook_id: str,
        *,
        profile: str | None = None,
    ) -> NotebookDetail:
        """Fetch detailed metadata, Sources, Studio Artifacts, and Generation Jobs."""
        cleaned_id = notebook_id.strip()
        if not cleaned_id:
            raise ValidationError("notebook_id must not be empty")
        session = self._ctx.load_active_session(profile)
        return await self._ctx.adapter.get_notebook(session, cleaned_id)

    async def create_notebook(
        self,
        title: str,
        *,
        profile: str | None = None,
    ) -> Notebook:
        """Create a new Notebook with the requested title."""
        cleaned_title = title.strip()
        if not cleaned_title:
            raise ValidationError("title must not be empty")
        session = self._ctx.load_active_session(profile)
        return await self._ctx.adapter.create_notebook(session, cleaned_title)

    async def ask_notebook(
        self,
        notebook_id: str,
        question: str,
        *,
        conversation_id: str | None = None,
        source_ids: list[str] | None = None,
        profile: str | None = None,
    ) -> GroundedAnswer:
        """Ask a question against a Notebook and return a Grounded Answer with Citations."""
        cleaned_id = notebook_id.strip()
        if not cleaned_id:
            raise ValidationError("notebook_id must not be empty")
        cleaned_question = question.strip()
        if not cleaned_question:
            raise ValidationError("question must not be empty")
        if source_ids is not None and len(source_ids) == 0:
            raise ValidationError("source_ids must not be empty when provided")
        session = self._ctx.load_active_session(profile)
        return await self._ctx.adapter.ask_notebook(
            session,
            cleaned_id,
            cleaned_question,
            conversation_id=conversation_id,
            source_ids=source_ids,
        )
