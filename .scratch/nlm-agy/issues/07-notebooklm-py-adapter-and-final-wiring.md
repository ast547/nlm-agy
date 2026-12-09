# 07: Concrete NotebooklmPyAdapter, production runtime wiring, and 9-tool contract audit

**What to build:** The sole concrete `NotebooklmPyAdapter` wrapping `notebooklm-py` (`NotebookLMClient`) behind the `NotebookAdapter` seam (per ADR 0001), wired into the production `nlm-agy` CLI and FastMCP server, along with Seam 3 contract tests and an end-to-end verification that the assembled MCP server exposes exactly the 9 approved non-destructive tools (per ADR 0002).

**Blocked by:** 02: Notebook discovery, creation, and Grounded Answer Q&A; 03: Polymorphic batch Source ingestion (source_add); 04: Async Studio Artifacts lifecycle and Video Overview customization; 05: Interactive CLI login in isolated browser and human-only CLI delete; 06: Antigravity plugin bundle, plugin install, and doctor diagnostics

**Status:** ready-for-agent

- [ ] `NotebooklmPyAdapter` implements every `NotebookAdapter` method (session verification, notebook list/get/create/delete, grounded Q&A with **Citations** and `conversation_id`/`source_ids`, heterogeneous **Source** uploads with indexing wait and delete, and all 9 **Studio Artifact** generators/status checks/downloads including `video` `VideoFormat`/`VideoStyle`/`custom_style_prompt`) while confining all `notebooklm-py` imports exclusively to the adapter module.
- [ ] Upstream authentication/session errors from `notebooklm-py` are reliably translated into domain `SESSION_EXPIRED` errors with the active **Profile** remediation command.
- [ ] Production `nlm-agy serve`, `status`, `delete`, and `doctor` wire `NotebooklmPyAdapter` using the active **Profile**'s persisted **Session** without launching a browser during MCP calls.
- [ ] Seam 3 contract tests verify all domain-to-client translations and error mappings against a stubbed `NotebookLMClient` with zero real network calls.
- [ ] An assembled MCP server test verifies that the registered tool set equals the exact 9 approved tools (`session_status`, `notebook_list`, `notebook_get`, `notebook_create`, `notebook_ask`, `source_add`, `artifact_start`, `artifact_status`, `artifact_download`) and contains zero `delete` operations, with full test suite, linter, and typechecker passing green.
