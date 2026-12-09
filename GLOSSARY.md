# NotebookLM Antigravity Integration

Интеграция исследовательских блокнотов Google NotebookLM с агентной средой Antigravity для двустороннего обмена первоисточниками, получения ответов с цитатами и выпуска производных материалов.

## Language

**Notebook**:
Удалённый тематический блокнот в Google NotebookLM, объединяющий набор **Sources**, историю вопросов и выпущенные **Studio Artifacts**.
_Avoid_: Gemini Notebook, Project, Workspace

**Source**:
Первоисточник знаний (веб-страница, YouTube-видео, файл или текстовая заметка), загруженный внутрь **Notebook**.
_Avoid_: Document, Attachment, Resource, File

**Grounded Answer**:
Ответ NotebookLM на вопрос к **Notebook**, сформированный исключительно по его **Sources** и подтверждённый **Citations**.
_Avoid_: Completion, Chat Reply, Summary

**Citation**:
Ссылка внутри **Grounded Answer** на конкретный **Source** и фрагмент текста, подтверждающий утверждение.
_Avoid_: Reference, Footnote, Link

**Studio Artifact**:
Производный материал (видеопересказ, аудиоподкаст, отчёт, майндмэп, презентация, инфографика, квиз, карточки или таблица), синтезированный NotebookLM из **Sources** выбранного **Notebook**.
_Avoid_: Asset, Export, Output, Media

**Generation Job**:
Асинхронная задача создания **Studio Artifact** на стороне NotebookLM, отслеживаемая от запуска до готовности к скачиванию или ошибки.
_Avoid_: Task, Background Run, Build

**Profile**:
Именованный локальный слот конфигурации пользователя, хранящий изолированную **Session** для конкретного аккаунта Google.
_Avoid_: User, Tenant, Workspace

**Session**:
Авторизованное состояние пользователя Google внутри **Profile**, дающее доступ к его **Notebooks**.
_Avoid_: Account, Credentials, Cookie Dump, Token
