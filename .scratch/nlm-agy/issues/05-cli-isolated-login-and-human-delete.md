# 05: Interactive CLI login in isolated browser and human-only CLI delete

**What to build:** Human-operated CLI commands for authenticating a **Profile** via an isolated Playwright browser (`nlm-agy login`) without touching the user's primary Chrome profile, plus explicit human-only CLI deletion commands for **Notebooks** and **Sources** (`nlm-agy delete`) while keeping destructive operations strictly absent from MCP.

**Blocked by:** 01: Bootstrap nlm-agy, Profile/Session store, and session_status vertical slice

**Status:** ready-for-agent

- [ ] `nlm-agy login [--profile <name>]` runs interactive Google login through an injectable browser-login adapter using an isolated browser profile directory and persists the resulting **Session** into the target **Profile** with `0700` directory and `0600` file permissions.
- [ ] Re-logging into an existing **Profile** cleanly replaces its stored **Session** while preserving `0600` permissions and leaving other named **Profiles** untouched.
- [ ] Explicit CLI delete commands allow a human operator to delete a **Notebook** or a **Source** (with clear confirmation / explicit flag guard so accidental deletion is prevented) and surface structured errors if **Session** is missing/expired or the target ID is not found.
- [ ] All CLI flows—including `--profile` / `NLM_AGY_PROFILE` precedence, permission enforcement, isolated login error handling, and human-only deletion—are verified through Seam 2 using temporary home directories and fake adapters.
