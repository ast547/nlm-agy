# 06: Antigravity plugin bundle, plugin install, and doctor diagnostics

**What to build:** Complete Antigravity plugin bundle for `nlm-agy` (`plugin.json`, `mcp_config.json`, agent `SKILL.md`, and `rules/AGENTS.md`), an idempotent `nlm-agy plugin install` command that installs or links the bundle into Antigravity's global plugins directory, and a comprehensive non-destructive `nlm-agy doctor` diagnostic command.

**Blocked by:** 01: Bootstrap nlm-agy, Profile/Session store, and session_status vertical slice; 05: Interactive CLI login in isolated browser and human-only CLI delete

**Status:** ready-for-agent

- [ ] The `nlm-agy` Antigravity plugin bundle contains a valid manifest using only supported top-level fields and unique name `nlm-agy`, a Stdio MCP server configuration prefixed as `nlm-agy`, concise `rules/AGENTS.md`, and an agent skill teaching compact workflows (passing the user's request language for `video`/`audio`, polite polling of `artifact_status`, and prompting the user to run `nlm-agy login` on auth errors).
- [ ] `nlm-agy plugin install` idempotently installs or links the bundle into the global Antigravity plugins directory (configurable via environment/temp home for tests) and reports clear status on first install and re-run.
- [ ] `nlm-agy doctor [--profile <name>]` executes and reports four non-destructive checks: **Session** existence and `0600` file permissions, live NotebookLM connectivity via lightweight notebook listing, Playwright browser availability, and `nlm-agy` Antigravity plugin installation status—returning non-zero exit code when any critical check fails and actionable remediation hints.
- [ ] Plugin bundle validity, idempotent installation, and every pass/fail branch of `nlm-agy doctor` (including overly permissive **Session** file permissions) are verified through Seam 2 against isolated temporary directories.
