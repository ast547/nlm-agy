# 02: Notebook discovery, creation, and Grounded Answer Q&A

**What to build:** End-to-end **Notebook** browsing, inspection, creation, and citation-grounded questioning over the FastMCP interface so an Antigravity agent can discover existing **Notebooks**, inspect their **Sources** and **Studio Artifacts** / **Generation Jobs**, spin up a new **Notebook**, and ask single- or multi-turn questions receiving a **Grounded Answer** with structured **Citations**.

**Blocked by:** 01: Bootstrap nlm-agy, Profile/Session store, and session_status vertical slice

**Status:** ready-for-agent

- [ ] `notebook_list` returns available **Notebooks** with concise metadata and supports optional filtering so context overhead stays small.
- [ ] `notebook_get` returns detailed metadata for a target **Notebook** together with its current **Sources** and existing **Studio Artifacts** / **Generation Jobs**, returning a structured not-found error for unknown IDs.
- [ ] `notebook_create` creates a new **Notebook** with the requested title and returns its identifier and metadata.
- [ ] `notebook_ask` queries a **Notebook** and returns a **Grounded Answer**, structured **Citations** linked to their **Sources**, and a `conversation_id` supporting multi-turn follow-up calls and optional `source_ids` scoping.
- [ ] All four tools return structured `SESSION_MISSING` / `SESSION_EXPIRED` errors with remediation instructions when authentication is invalid, verified through Seam 1 against `FakeNotebookAdapter`.
