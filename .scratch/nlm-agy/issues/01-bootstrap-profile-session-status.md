# 01: Bootstrap nlm-agy, Profile/Session store, and session_status vertical slice

**What to build:** A working Python 3.13 + `uv` project for `nlm-agy` with automated testing, linting, and strict typechecking wired from day one, delivering the end-to-end **Profile**/**Session** lifecycle check: users can inspect active **Profile** readiness via `nlm-agy status`, launch the Stdio MCP server via `nlm-agy serve`, and Antigravity agents can call `session_status` over FastMCP to verify **Session** health without exposing secrets or launching a browser.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Project is packaged with Python 3.13 + `uv` exposing the `nlm-agy` CLI entry point, with `pytest`, `pytest-asyncio`, `ruff`, typechecking, and sensible git ignore rules configured and passing green.
- [ ] Domain models (**Notebook**, **Source**, **Grounded Answer**, **Citation**, **Studio Artifact**, **Generation Job**, **Profile**, **Session**), structured domain errors (`SESSION_MISSING`, `SESSION_EXPIRED`), and the narrow `NotebookAdapter` protocol with an in-memory `FakeNotebookAdapter` exist independently of `notebooklm-py`.
- [ ] The **Profile** store resolves the active **Profile** in strict precedence (`--profile` flag → `NLM_AGY_PROFILE` env var → `default`), stores **Session** state strictly outside any repository, and enforces `0700` directory and `0600` file permissions.
- [ ] Calling `session_status` through the public MCP interface (Seam 1) reports active **Profile**, readiness status, and never leaks raw cookie or token contents; missing or expired **Session** returns structured `SESSION_MISSING` / `SESSION_EXPIRED` errors with the exact `nlm-agy login --profile <name>` command.
- [ ] Invoking `nlm-agy status` through the public CLI (Seam 2) reflects missing, valid, and expired **Session** states accurately for default and named **Profiles**.
