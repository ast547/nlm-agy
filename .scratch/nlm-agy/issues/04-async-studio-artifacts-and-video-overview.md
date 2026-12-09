# 04: Async Studio Artifacts lifecycle and Video Overview customization

**What to build:** Non-blocking **Generation Job** workflow (`artifact_start`, `artifact_status`, `artifact_download`) over FastMCP covering all 9 **Studio Artifact** kinds—including fully customizable `video` («видеопересказ»)—so an Antigravity agent can trigger generation without hitting stdio timeouts, poll progress, and safely download finished files into the local workspace.

**Blocked by:** 01: Bootstrap nlm-agy, Profile/Session store, and session_status vertical slice

**Status:** ready-for-agent

- [ ] `artifact_start` supports all 9 **Studio Artifact** kinds (`video`, `audio`, `report`, `mind_map`, `slide_deck`, `infographic`, `quiz`, `flashcards`, `data_table`) with shared fields (`notebook_id`, `kind`, optional `instructions`, optional `language`, optional `source_ids`) and typed per-kind `options`, returning a **Generation Job** handle immediately without blocking on completion.
- [ ] For `video` («видеопересказ»), `artifact_start` validates `format` (`explainer`, `brief`, `cinematic`, `short`), `style` (`auto_select`, `classic`, `whiteboard`, `heritage`, `paper_craft`, `watercolor`, `anime`, `retro_print`, `kawaii`, `custom`), requires non-empty `custom_style_prompt` when `style="custom"`, and rejects invalid combinations cleanly.
- [ ] For `audio`, `report`, `slide_deck`, and the remaining kinds, `artifact_start` validates their typed `options` and does not hardcode an output language when `language` is omitted.
- [ ] `artifact_status` reports current **Generation Job** state (`in_progress`, `completed`, `failed`), artifact metadata, and failure details when present.
- [ ] `artifact_download` downloads completed **Studio Artifacts** to an explicit `output_path` or the deterministic workspace default (`artifacts/notebooklm/<notebook_slug>/<kind>-<artifact_id>.<ext>`), creates parent directories, refuses to overwrite an existing file unless `overwrite=True`, and returns the absolute file path, byte size, and kind—all verified through Seam 1 against real temporary disks.
