# nlm-agy: Custom NotebookLM Integration for Antigravity

**Status:** ready-for-agent

## Problem Statement

Агент Antigravity не имеет встроенного доступа к Google NotebookLM: исследовательские **Notebooks**, собранные в них **Sources**, цитируемые **Grounded Answers** и генерация **Studio Artifacts** (включая видеопересказы) остаются отрезанными от локального рабочего процесса разработки. Готовые сторонние MCP-обёртки страдают от трёх системных проблем: они раздувают контекст агента десятками мелких CRUD-инструментов (28–35 тулов), разрешают агенту деструктивные удаления данных и не изолируют интерактивную браузерную авторизацию от MCP stdio-потока, что приводит к зависаниям, таймаутам на длительной генерации и утечке сессионных данных в основной профиль браузера или репозиторий.

## Solution

Создать собственный инструмент `nlm-agy` — единый плагин Antigravity со Stdio MCP-сервером и терминальным CLI-компаньоном, построенный на Python 3.13 + `uv` и официальном `mcp` SDK (`FastMCP`) поверх изолированного адаптера к `notebooklm-py`. Агент получает компактный недеструктивный интерфейс из ровно 9 глубоких MCP-инструментов для чтения, цитируемых вопросов, пакетного добавления **Sources** и неблокирующего выпуска всех 9 видов **Studio Artifacts** (включая настраиваемый видеопересказ `video`), тогда как человек управляет входом через изолированный браузер, несколькими **Profiles**, диагностикой (`doctor`), ручным удалением и установкой плагина Antigravity через CLI.

## User Stories

1. As a developer using Antigravity, I want to authenticate with Google NotebookLM through an interactive CLI login in an isolated browser window, so that my primary personal Chrome profile is never touched or scraped.
2. As a developer with multiple Google accounts, I want to manage named **Profiles** (defaulting to `default` and selectable via CLI flag or environment variable), so that I can keep research and work **Sessions** completely separated.
3. As a security-conscious developer, I want every **Session** stored strictly outside any project repository with owner-only file permissions (`0600`), so that session secrets can never be accidentally committed to git or read by other local users.
4. As a developer, I want to run a single `doctor` diagnostic command from the CLI, so that I can verify **Session** file permissions, live connectivity to NotebookLM, Playwright browser availability, and Antigravity plugin installation status in one step.
5. As an Antigravity agent, I want to call `session_status` to check whether the active **Profile** has a valid **Session** without exposing any secret values, so that I know whether NotebookLM tools are ready before starting a workflow.
6. As an Antigravity agent, I want every MCP tool to immediately return a structured `SESSION_MISSING` or `SESSION_EXPIRED` error containing the exact terminal login command whenever authentication is invalid, so that the MCP stdio transport never hangs or tries to pop open a browser window.
7. As an Antigravity agent, I want to list and filter available **Notebooks** via `notebook_list`, so that I can discover the right knowledge base for the user's current task with minimal context overhead.
8. As an Antigravity agent, I want to inspect a **Notebook** via `notebook_get` to see its metadata, existing **Sources**, and existing **Studio Artifacts** / **Generation Jobs**, so that I can orient myself before asking questions or triggering new work.
9. As an Antigravity agent, I want to create a new **Notebook** via `notebook_create`, so that I can spin up a dedicated research space directly from a coding session.
10. As an Antigravity agent, I want to query a **Notebook** via `notebook_ask` and receive a **Grounded Answer** accompanied by structured **Citations**, so that my code and writing stay anchored to verified primary material rather than hallucinated recall.
11. As an Antigravity agent, I want to pass an optional `conversation_id` into `notebook_ask`, so that I can ask multi-turn follow-up questions while preserving NotebookLM's conversational context.
12. As an Antigravity agent, I want to optionally scope `notebook_ask` to a subset of `source_ids`, so that answers rely only on specific **Sources** inside a large **Notebook**.
13. As an Antigravity agent, I want to upload a batch of heterogeneous **Sources** (local files from the workspace, web URLs, YouTube URLs, and raw text with a title) through a single polymorphic `source_add` tool, so that I do not have to juggle separate tools per source type.
14. As an Antigravity agent, I want `source_add` to validate that local files exist before making network calls, so that typos or missing paths fail fast with clear diagnostics.
15. As an Antigravity agent, I want `source_add` to wait by default (up to a bounded timeout) for NotebookLM to finish indexing newly uploaded **Sources**, so that a subsequent `notebook_ask` call sees the fresh material immediately.
16. As an Antigravity agent, I want `source_add` to report per-item outcomes (`succeeded` and `failed` with reasons) on partial batch failures without rolling back successful uploads, so that one broken URL does not discard ten valid **Sources**.
17. As an Antigravity agent, I want to start creating any of the 9 **Studio Artifact** kinds (`video`, `audio`, `report`, `mind_map`, `slide_deck`, `infographic`, `quiz`, `flashcards`, `data_table`) through a single `artifact_start` tool, so that the MCP tool surface stays compact and token-efficient.
18. As a user requesting a video overview («видеопересказ»), I want to customize `video` **Studio Artifacts** by choosing format (`explainer`, `brief`, `cinematic`, `short`), visual style (`auto_select`, `classic`, `whiteboard`, `heritage`, `paper_craft`, `watercolor`, `anime`, `retro_print`, `kawaii`, `custom`), a required `custom_style_prompt` when `style="custom"`, target `language`, custom `instructions`, and optional `source_ids`, so that the resulting video matches the exact audience and visual style I need.
19. As a user requesting other **Studio Artifacts**, I want typed kind-specific options for `audio` (format and length), `report` (template format), `slide_deck` (presenter/detailed format and length), and supported options for `infographic`, `quiz`, `flashcards`, `mind_map`, and `data_table`, so that invalid combinations are caught cleanly before calling NotebookLM.
20. As a multilingual user, I want the server not to hardcode an output language while the bundled Antigravity skill instructs the agent to pass the user's request language (such as `"ru"` for Russian prompts), so that video overviews and audio overviews come out in the right language automatically.
21. As an Antigravity agent, I want `artifact_start` to return a **Generation Job** immediately without blocking for minutes, so that MCP tool calls never drop due to stdio client timeouts.
22. As an Antigravity agent, I want to poll **Generation Job** progress via `artifact_status`, so that I can check whether a **Studio Artifact** is still in progress, completed, or failed before attempting download.
23. As an Antigravity agent, I want to download a completed **Studio Artifact** (`.mp4`, `.m4a`, `.md`, `.json`, `.pdf`, etc.) directly into the local workspace via `artifact_download` and receive the absolute file path and byte size, so that the user can immediately inspect or use the artifact in their project.
24. As a developer, I want `artifact_download` to refuse silently overwriting an existing local file unless `overwrite=True` is explicitly passed, so that previously downloaded **Studio Artifacts** are never lost by accident.
25. As a developer, I want zero destructive `delete` operations exposed to the MCP agent while retaining explicit human-operated `delete` commands in the CLI for **Notebooks** and **Sources**, so that an autonomous agent can never erase my research data.
26. As a developer, I want to install or link `nlm-agy` as a global Antigravity plugin via a single CLI command (`nlm-agy plugin install`), so that the MCP server, agent skill instructions, and rules become available across all workspaces and can be toggled from Antigravity Customizations.

## Implementation Decisions

- **Runtime and Packaging:** Built with Python 3.13 and `uv`, exposing a single CLI entry point (`nlm-agy`) that also launches the Stdio MCP server (for example via a dedicated `serve` subcommand) and installs the Antigravity plugin bundle.
- **Adapter Seam (per ADR 0001):** All interaction with `notebooklm-py` is strictly confined to one concrete adapter module implementing a narrow domain gateway protocol (`NotebookAdapter`). Domain models (**Notebook**, **Source**, **Grounded Answer**, **Citation**, **Studio Artifact**, **Generation Job**, **Profile**, **Session**) and structured domain errors live independently of `notebooklm-py` so the service layer, MCP layer, CLI layer, and tests never import third-party client types.
- **Session and Profile Management:** A dedicated **Profile** store manages named profiles in an external user configuration directory outside any repository, enforcing `0600` permissions on persisted **Session** state files and `0700` on profile directories. Active profile resolution follows deterministic precedence: explicit CLI flag (`--profile`), then `NLM_AGY_PROFILE` environment variable, then `default`.
- **Interactive Authentication Boundary:** Interactive Google login lives exclusively in the CLI (`nlm-agy login`) using an isolated Playwright browser profile (never reading or mutating the user's primary Chrome profile). The MCP server never launches a browser; missing or expired sessions are mapped to structured error payloads (`SESSION_MISSING` / `SESSION_EXPIRED`) containing the exact `nlm-agy login --profile <name>` remediation command.
- **Non-Destructive Deep MCP Contract (per ADR 0002):** The FastMCP server registers exactly 9 tools:
  - `session_status`
  - `notebook_list`
  - `notebook_get`
  - `notebook_create`
  - `notebook_ask`
  - `source_add`
  - `artifact_start`
  - `artifact_status`
  - `artifact_download`
  No delete tools are registered on the MCP server. Destructive deletion of **Notebooks** and **Sources** exists solely as explicit CLI commands requiring human intent.
- **Polymorphic Source Ingestion (`source_add`):** Accepts a non-empty list of typed source descriptors (local file path, web URL, YouTube URL, or inline text with title). Local file existence and readability are checked upfront before network dispatch. By default (`wait=True`, bounded timeout such as 60 seconds), the service polls newly submitted **Sources** until indexed or timed out. Partial failures are isolated per item, returning structured `succeeded` and `failed` lists.
- **Polymorphic Studio Artifacts & Async Lifecycle (`artifact_start` / `artifact_status` / `artifact_download`):**
  - Supports all 9 `ArtifactKind` values: `video` («видеопересказ»), `audio`, `report`, `mind_map`, `slide_deck`, `infographic`, `quiz`, `flashcards`, `data_table`.
  - `artifact_start` accepts shared fields (`notebook_id`, `kind`, optional `instructions`, optional `language`, optional `source_ids`) plus a kind-validated typed `options` payload. For `video`, validates `format` (`explainer`, `brief`, `cinematic`, `short`), `style` (`auto_select`, `classic`, `whiteboard`, `heritage`, `paper_craft`, `watercolor`, `anime`, `retro_print`, `kawaii`, `custom`), and requires non-empty `custom_style_prompt` whenever `style="custom"` (and rejects `custom_style_prompt` when `style != "custom"` or maps cleanly per schema). `artifact_start` returns a **Generation Job** handle immediately without blocking on completion.
  - `artifact_status` returns current **Generation Job** state (`in_progress`, `completed`, `failed`) plus artifact metadata and any error detail.
  - `artifact_download` writes completed **Studio Artifacts** to either a caller-supplied destination path or a deterministic default location under the active workspace (`artifacts/notebooklm/<notebook_slug>/<kind>-<artifact_id>.<ext>`), creating parent directories as needed, refusing to overwrite an existing file unless `overwrite=True`, and returning absolute path, byte size, and kind.
- **Diagnostics (`nlm-agy doctor`):** Runs a non-destructive multi-check report covering **Session** presence and `0600` file permissions, live NotebookLM API reachability via a lightweight notebook listing, Playwright browser availability for re-login, and whether the `nlm-agy` plugin is properly installed in Antigravity's global plugins directory.
- **Antigravity Plugin Bundle (`nlm-agy plugin install`):** Packages the plugin manifest (`plugin.json` using only supported schema fields and unique global name `nlm-agy`), stdio MCP config (`mcp_config.json` prefixed as `nlm-agy`), an agent skill teaching compact workflows (including passing the user's request language for `video`/`audio`, polling `artifact_status` politely instead of busy-looping, and instructing the user to run `nlm-agy login` on auth errors), and concise rules (`rules/AGENTS.md`). The CLI installs or symlinks the bundle into Antigravity's global plugins directory idempotently.

## Testing Decisions

- **What makes a good test:** Tests verify observable external behavior at public boundaries using independent expected values (known-good payloads, structured error codes, real files on temporary disks), never asserting on private helper methods or internal collaborator call sequences. Tests must survive internal refactoring unchanged.
- **Agreed Testing Seams:**
  1. **Seam 1 — Public MCP Interface (Primary):** Exercise all 9 registered MCP tools through FastMCP's public tool-invocation boundary backed by an in-memory `FakeNotebookAdapter` and real temporary filesystem directories. Verifies exact 9-tool registry (and absence of any delete tool), schema validation for all 9 **Studio Artifact** kinds including `video` («видеопересказ») option rules, structured `SESSION_MISSING` / `SESSION_EXPIRED` responses, batch `source_add` pre-validation / waiting / partial failure reporting, and `artifact_download` path creation + `overwrite=False` guard.
  2. **Seam 2 — Public CLI & Antigravity Plugin Installer:** Invoke the `nlm-agy` CLI entry point against isolated temporary home/config/plugin directories, `FakeNotebookAdapter`, and a fake interactive browser login adapter. Verifies `--profile` / `NLM_AGY_PROFILE` resolution, `0600` permission creation and auditing in `doctor`, human-only CLI deletion of **Notebooks** and **Sources**, and generation/installation of a valid Antigravity plugin bundle.
  3. **Seam 3 — `NotebooklmPyAdapter` Contract Mapping:** Exercise the concrete adapter against a stubbed `NotebookLMClient` with no network I/O. Verifies translation of domain types (especially `video` format/style/custom prompt enums, remaining 8 artifact kinds, **Citations**, and **Generation Job** statuses) and mapping of upstream authentication failures to `SESSION_EXPIRED`.
- **Prior Art:** This is a greenfield repository with no existing test suite yet. Establish `pytest` and `pytest-asyncio` with strict typing (`mypy` or `pyright`) and linting (`ruff`) wired into the project's check commands from the first slice.

## Out of Scope

- Official Google Cloud NotebookLM Enterprise (`discoveryengine.googleapis.com`) REST API adapter and `gcloud` IAM authentication (can be added later as a second adapter on the same seam).
- Destructive deletion of **Notebooks**, **Sources**, or **Studio Artifacts** from MCP tools exposed to autonomous agents.
- Scraping or reading cookies directly from the user's primary personal Chrome browser profile.
- Visual web UI / MCP App dashboard for browsing notebooks or playing downloaded videos inside Antigravity.
- Publishing `nlm-agy` to public PyPI or the public Antigravity Marketplace catalog.
- Live end-to-end Google NotebookLM network calls inside the default automated test suite (optional manual smoke check only).

## Further Notes

- Domain terminology throughout this spec adheres to `GLOSSARY.md` (**Notebook**, **Source**, **Grounded Answer**, **Citation**, **Studio Artifact**, **Generation Job**, **Profile**, **Session**).
- Architectural constraints are locked in `docs/adr/0001-wrap-notebooklm-py-behind-adapter-seam.md` and `docs/adr/0002-non-destructive-deep-mcp-surface.md`.
- Because `nlm-agy login` requires a human to authenticate interactively in a browser window, an optional `/wizard` setup script can later wrap first-time onboarding (`uv` install, Playwright browser setup, `nlm-agy login`, `nlm-agy plugin install`, `nlm-agy doctor`) once the CLI is built.
