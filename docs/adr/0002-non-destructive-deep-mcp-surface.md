# Non-destructive deep MCP surface with async Studio Artifacts

MCP-интерфейс `nlm-agy` для агента Antigravity намеренно ограничен 9 глубокими полиморфными инструментами (`session_status`, `notebook_list`, `notebook_get`, `notebook_create`, `notebook_ask`, `source_add`, `artifact_start`, `artifact_status`, `artifact_download`) и не содержит операций удаления (`delete`). Генерация **Studio Artifacts** выполняется строго через неблокирующий цикл **Generation Job** (`start → status → download`), а удаление **Notebooks** и **Sources** доступно только человеку через терминальный CLI.

## Considered Options

- **Экспонировать 30+ гранулярных CRUD-инструментов (включая `delete` и отдельные тулы под каждый тип источника и артефакта):** привычно для готовых обёрток, но тратит тысячи токенов контекста на каждый ход агента и создаёт риск случайного удаления исследовательских данных.
- **Синхронное ожидание генерации Studio Artifacts внутри одного MCP-вызова:** проще для агента, но регулярно обрывается по таймаутам MCP stdio-клиента на видеопересказах и аудиоподкастах (1–5+ минут).

## Consequences

- Новые типы **Sources** и **Studio Artifacts** расширяются через типизированные схемы параметров (`options`) внутри `source_add` и `artifact_start`, не раздувая количество MCP-инструментов.
- Агент не может случайно удалить **Notebook** или **Source**; при протухании **Session** любой MCP-инструмент мгновенно возвращает структурированную ошибку (`SESSION_MISSING` / `SESSION_EXPIRED`) с командой `nlm-agy login`, никогда не открывая браузер из MCP stdio.
