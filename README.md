# AirV — AI-Native Video Editor & Universal Plugin

Минималистичный headless-видеоредактор **чисто для нейросетей и ИИ-агентов** (без тяжелого GUI, 100% JSON/CLI/MCP/OpenAPI) и **универсальный плагин** для любых ИИ (Antigravity, Claude, Cursor, Windsurf, Cline, Gemini CLI, Codex, ChatGPT Actions, LangChain, CrewAI, n8n, Ollama).

- **0 внешних Python-зависимостей** (только stdlib + FFmpeg/ffprobe).
- **Недеструктивный JSON-таймлайн** (`.airv.json`) + одношаговые команды.
- **Vision-режим для ИИ**: `contact_sheet` склеивает видео в 1 сетку кадров с таймкодами (экономит токены).
- **Один `airv.exe` за всё отвечает** (с иконкой, встроенными `ffmpeg.exe`/`ffprobe.exe` и мини-окном мониторинга, которое в реальном времени показывает, что делает нейросеть через MCP, HTTP или CLI).
- **Сборка в один `airv.exe`** через GitHub Actions (без консоли при двойном клике, с сохранением работы `airv.exe mcp` / `call` / `schema`).

## Запуск

- Двойной клик по `airv.exe` — откроет **мини-интерфейс монитора** и сразу поднимет `http://127.0.0.1:8765` (кнопки `Copy MCP`, `Copy OpenAPI`, `Clear`, `On top`).
- В том же окне в реальном времени видны вызовы от **любой** нейросети (даже подключённой через `airv.exe mcp` или CLI).

## Инструменты (17 шт.)

`doctor`, `probe`, `create_project`, `get_project`, `add_clip`, `add_overlay`, `add_filter`, `edit_project`, `render_project`, `quick_cut`, `concat_videos`, `resize_aspect`, `change_speed`, `burn_subtitles`, `extract_audio`, `extract_frames`, `contact_sheet`.

## Универсальное подключение к любой нейросети

1. **MCP stdio** (Antigravity, Claude Desktop/Code, Cursor, Windsurf, Cline, Gemini CLI, Codex, Zed):
   ```json
   { "mcpServers": { "airv": { "command": "airv.exe", "args": ["mcp"] } } }
   ```
   Готовые конфиги лежат в `plugin/` (`plugin.json`, `mcp_config.json`, `skills/airv-editor/SKILL.md`, `rules/AGENTS.md`, `configs/`).

2. **HTTP REST + OpenAPI 3.1** (ChatGPT Actions, Open WebUI, n8n, LangChain, свои скрипты):
   ```bash
   airv.exe serve --port 8765
   # OpenAPI: GET http://127.0.0.1:8765/openapi.json
   # Вызов:   POST http://127.0.0.1:8765/tools/probe  {"path": "input.mp4"}
   ```

3. **CLI JSON** (любой агент с доступом к терминалу):
   ```bash
   airv.exe call probe '{"path":"input.mp4"}'
   ```

4. **Экспорт схем под любой LLM API**:
   ```bash
   airv.exe schema --format openai     # OpenAI / Groq / DeepSeek / Ollama
   airv.exe schema --format anthropic  # Claude API
   airv.exe schema --format gemini     # Gemini API
   airv.exe schema --format openapi    # REST / GPT Actions
   airv.exe schema --format mcp        # MCP
   ```

## Сборка `.exe` через GitHub Actions

Файл [`.github/workflows/build-exe.yml`](.github/workflows/build-exe.yml) автоматически:
1. Гоняет unit-тесты.
2. Скачивает `ffmpeg.exe` и `ffprobe.exe` и вшивает их внутрь `airv.exe`.
3. Собирает `dist/airv.exe` и архив `airv-windows-x64.zip` (с папкой `plugin/`).
4. При пуше тега `v*` публикует GitHub Release.

## Локальный запуск из исходников

```bash
python main.py doctor
python main.py mcp
python -m unittest discover -s tests -v
```
