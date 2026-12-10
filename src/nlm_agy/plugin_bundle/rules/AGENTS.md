# NotebookLM (`nlm-agy`)

- Use the `nlm-agy` MCP tools for all Google NotebookLM tasks; never scrape `notebooklm.google.com` or read the user's primary browser profile.
- When any `nlm-agy` tool returns `SESSION_MISSING` or `SESSION_EXPIRED`, stop and instruct the user to run the exact `nlm-agy login --profile <name>` command in their terminal.
- Deleting **Notebooks** or **Sources** is human-only via CLI (`nlm-agy delete`); never attempt destructive workarounds.
