# 03: Polymorphic batch Source ingestion (source_add)

**What to build:** End-to-end polymorphic `source_add` MCP tool allowing an Antigravity agent to upload a heterogeneous batch of **Sources** (local files from the workspace, web URLs, YouTube URLs, and inline text with a title) into a **Notebook**, fail fast on missing local files, wait for NotebookLM indexing by default, and receive isolated per-item success and failure outcomes.

**Blocked by:** 01: Bootstrap nlm-agy, Profile/Session store, and session_status vertical slice

**Status:** ready-for-agent

- [ ] `source_add` accepts a non-empty list of typed **Source** descriptors covering local file paths, web URLs, YouTube URLs, and inline text with title, rejecting empty batches or malformed descriptors cleanly.
- [ ] Local file descriptors are validated for existence and readability before dispatching network/adapter calls.
- [ ] By default (`wait=True`, with a configurable bounded timeout defaulting to 60 seconds), `source_add` waits for uploaded **Sources** to finish indexing so an immediate `notebook_ask` sees the new material; `wait=False` returns immediately after submission.
- [ ] Partial batch failures are isolated per item: valid **Sources** remain uploaded and the response reports explicit `succeeded` and `failed` lists with clear error reasons.
- [ ] All behaviors, including missing files, indexing timeouts, partial failures, and expired **Session** errors, are verified through Seam 1 using real temporary files and `FakeNotebookAdapter`.
