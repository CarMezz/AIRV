---
name: airv-editor
description: Universal AI-native video editing via AirV MCP, OpenAPI HTTP, or CLI JSON tools (probe, timeline project, cuts, overlays, filters, subtitles, aspect reframe, audio extraction, contact sheets, render).
---

# AirV AI Video Editor

Use AirV whenever you need to inspect, cut, merge, reframe, caption, filter, or render video/audio files.

## Recommended Workflow

1. **Check runtime:** Call `doctor` once per session if FFmpeg status is unknown.
2. **Inspect inputs first:** Call `probe` on every source file to get duration, fps, resolution, and whether an audio track exists.
3. **See the video cheaply:** Call `contact_sheet` (one tiled image with timestamps) before picking cut points, or `extract_frames` for specific moments.
4. **Choose edit mode:**
   - Single-step ops: `quick_cut`, `concat_videos`, `resize_aspect`, `change_speed`, `burn_subtitles`, `extract_audio`.
   - Multi-step / repeatable edits: `create_project` -> `add_clip` / `add_overlay` / `add_filter` / `edit_project` -> `render_project` (use `dry_run: true` to inspect the FFmpeg command first if unsure).
5. **Verify output:** Call `probe` and/or `contact_sheet` on the rendered output before declaring completion.

## Transports (universal for all neural networks)

- **MCP stdio:** `airv.exe mcp` (Antigravity, Claude Desktop/Code, Cursor, Windsurf, Cline, Gemini CLI, Codex, Zed).
- **HTTP + OpenAPI 3.1:** `airv.exe serve --port 8765` -> `GET /openapi.json`, `POST /tools/<name>`.
- **CLI JSON:** `airv.exe call <tool> '<json>'`.
- **Schemas:** `airv.exe schema --format openai|anthropic|gemini|openapi|mcp|universal`.
