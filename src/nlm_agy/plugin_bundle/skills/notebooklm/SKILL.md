---
name: notebooklm
description: Query Google NotebookLM Notebooks with grounded Citations, ingest Sources, and generate Studio Artifacts (including video and audio overviews) via nlm-agy MCP tools.
---

# NotebookLM Workflow (`nlm-agy`)

Use the 9 non-destructive `nlm-agy` MCP tools to work with Google NotebookLM **Notebooks**, **Sources**, **Grounded Answers**, and **Studio Artifacts**.

## 1. Check Session Readiness

- Call `session_status` (or `notebook_list`) before starting multi-step work.
- On `SESSION_MISSING` or `SESSION_EXPIRED`, stop immediately and ask the user to run the exact `nlm-agy login --profile <name>` command returned in the error payload.

## 2. Discover, Inspect, and Query

- Use `notebook_list` to find an existing **Notebook**, `notebook_get` to inspect its **Sources** and existing **Studio Artifacts** / **Generation Jobs**, or `notebook_create` to create a new **Notebook**.
- Use `notebook_ask` to obtain a **Grounded Answer** with **Citations**. Pass `conversation_id` for follow-up turns and `source_ids` to scope answers to specific **Sources**.

## 3. Ingest Sources

- Use `source_add` with typed descriptors (`file`, `web_url`, `youtube_url`, or `text` with `title`).
- When a batch has partial failures, report the `failed` items and their reasons while keeping the `succeeded` **Sources**.

## 4. Generate and Download Studio Artifacts

1. **Start (`artifact_start`):**
   - For `video` and `audio`, pass `language` matching the user's request language (e.g., `"ru"` for Russian prompts, `"en"` for English prompts).
   - For `video`, set `format` (`explainer`, `brief`, `cinematic`, `short`) and `style`; when `style="custom"`, provide a non-empty `custom_style_prompt`.
2. **Poll politely (`artifact_status`):**
   - `artifact_start` returns a **Generation Job** immediately. Poll `artifact_status` at a polite interval (wait a few seconds between checks; avoid tight busy-loops) until `status` is `completed` or `failed`.
3. **Download (`artifact_download`):**
   - Download completed artifacts to the workspace or requested path. Keep `overwrite=False` unless the user explicitly asks to replace an existing file.
