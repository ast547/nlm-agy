# nlm-agy

Google NotebookLM Stdio MCP server, CLI companion, and Antigravity plugin (`MIT` License).

`nlm-agy` connects Antigravity agents to your Google NotebookLM **Notebooks** through a compact, non-destructive 9-tool MCP surface while keeping interactive browser authentication, profile management, diagnostics, and destructive deletes strictly in the human-operated CLI.

## Quickstart

```bash
# 1. Install dependencies (Python 3.13 + uv)
uv sync --frozen

# 2. Install Playwright Chromium (fallback when system Chrome is unavailable)
uv run playwright install chromium

# 3. Sign in to Google NotebookLM in an isolated browser window
uv run nlm-agy login

# 4. Install the Antigravity plugin globally (~/.gemini/config/plugins/nlm-agy)
uv run nlm-agy plugin install

# 5. Verify permissions, live NotebookLM connectivity, browser, and plugin status
uv run nlm-agy doctor
```

## MCP Surface (9 Non-Destructive Tools)

- `session_status` — verify active **Profile** and **Session** readiness (never leaks raw cookies or tokens).
- `notebook_list` / `notebook_get` / `notebook_create` — discover, inspect, and create **Notebooks**.
- `notebook_ask` — query a **Notebook** for a **Grounded Answer** with structured **Citations** (`conversation_id` and `source_ids` supported).
- `source_add` — polymorphic batch ingestion (`file`, `web_url`, `youtube_url`, `text` with `title`) with upfront file checks and bounded indexing wait.
- `artifact_start` / `artifact_status` / `artifact_download` — non-blocking **Generation Job** lifecycle for all 9 **Studio Artifact** kinds:
  - `video` (Video Overview / «видеопересказ» with `format`, `style`, `custom_style_prompt`, `language`, `instructions`, `source_ids`)
  - `audio`, `report`, `mind_map`, `slide_deck`, `infographic`, `quiz`, `flashcards`, `data_table`

Destructive deletion (`nlm-agy delete notebook` / `nlm-agy delete source`) is intentionally excluded from MCP and available only in the CLI for human operators.

## Security & Session Management

- **External Session Storage (`0700` / `0600`):** **Sessions** are stored strictly outside any git repository under `~/.config/nlm-agy/profiles/<profile>/session.json` with `0700` directory and `0600` file permissions (audited by `nlm-agy doctor`).
- **Isolated Browser Profile:** `nlm-agy login` launches an isolated browser profile directory (`--browser auto` prefers system Google Chrome without `--enable-automation`) and never reads or modifies your personal Chrome profile.
- **No Browser Launch from MCP:** Missing or expired **Sessions** immediately return structured `SESSION_MISSING` / `SESSION_EXPIRED` errors with the exact `nlm-agy login --profile <name>` command.
- **Session Rotation & Incident Response:** If a **Session** is suspected compromised or expired, revoke active sessions in your Google Account security settings and run:
  ```bash
  uv run nlm-agy login --fresh --profile <name>
  ```
- **Secret Scanning & Pre-commit Hooks:** Install local hooks with `pre-commit install` (runs `gitleaks`, `detect-private-key`, and `ruff`). Every push and pull request to `main` is scanned by `.github/workflows/ci.yml` (`gitleaks` over full git history + `pytest`, `ruff`, `mypy`).

## License

Licensed under the [MIT License](LICENSE).
