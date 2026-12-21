"""Single source of truth for AirV tool schemas (MCP, OpenAI, Anthropic, Gemini, OpenAPI)."""

from __future__ import annotations

from typing import Any

from . import __version__

TOOL_DEFS: list[dict[str, Any]] = [
    {
        "name": "doctor",
        "description": "Check AirV environment: version, Python version, bundled/system ffmpeg and ffprobe paths.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "probe",
        "description": "Inspect media file metadata (duration, fps, width, height, codecs, streams, bitrate, size) via ffprobe.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to video, audio, or image file."},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "create_project",
        "description": "Create a non-destructive JSON timeline project file (.airv.json) for declarative multi-step video editing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": "Output JSON project file path."},
                "width": {"type": "integer", "default": 1920},
                "height": {"type": "integer", "default": 1080},
                "fps": {"type": "number", "default": 30},
                "bg_color": {"type": "string", "default": "black", "description": "FFmpeg color name or #RRGGBB."},
                "sample_rate": {"type": "integer", "default": 48000},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_project",
        "description": "Read the full JSON state of an AirV timeline project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "add_clip",
        "description": "Add a video, image, or audio clip to an AirV timeline project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "source": {"type": "string", "description": "Path to input media file."},
                "track": {"type": "string", "enum": ["video", "audio"], "default": "video"},
                "in_sec": {"type": "number", "default": 0, "description": "Source trim start in seconds."},
                "out_sec": {"type": ["number", "null"], "default": None, "description": "Source trim end in seconds."},
                "duration_sec": {"type": ["number", "null"], "default": None, "description": "Required for still images; optional override."},
                "start_sec": {"type": ["number", "null"], "default": None, "description": "Timeline placement for audio track (defaults to end)."},
                "speed": {"type": "number", "default": 1.0, "description": "Playback speed multiplier (0.25 to 4.0)."},
                "volume": {"type": "number", "default": 1.0, "description": "Audio gain multiplier (0.0 to 4.0)."},
                "fade_in": {"type": "number", "default": 0.0},
                "fade_out": {"type": "number", "default": 0.0},
                "fit": {"type": "string", "enum": ["contain", "cover", "stretch"], "default": "contain"},
                "filter_preset": {
                    "type": ["string", "null"],
                    "default": None,
                    "description": "Optional preset: grayscale, sepia, cinematic, warm, cool, vivid, blur, sharpen, hflip, vflip, loudnorm, denoise.",
                },
                "custom_vf": {"type": ["string", "null"], "default": None, "description": "Optional raw FFmpeg video filter."},
                "custom_af": {"type": ["string", "null"], "default": None, "description": "Optional raw FFmpeg audio filter."},
                "clip_id": {"type": ["string", "null"], "default": None},
            },
            "required": ["project_path", "source"],
            "additionalProperties": False,
        },
    },
    {
        "name": "add_overlay",
        "description": "Add a timed text or image/video PiP overlay to an AirV timeline project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "kind": {"type": "string", "enum": ["text", "image"], "default": "text"},
                "text": {"type": ["string", "null"], "default": None},
                "source": {"type": ["string", "null"], "default": None, "description": "Image path for kind=image."},
                "start_sec": {"type": "number", "default": 0.0},
                "end_sec": {"type": ["number", "null"], "default": None},
                "x": {"type": "string", "default": "(w-text_w)/2", "description": "FFmpeg X expression or pixels."},
                "y": {"type": "string", "default": "h-text_h-48", "description": "FFmpeg Y expression or pixels."},
                "font_size": {"type": "integer", "default": 48},
                "color": {"type": "string", "default": "white"},
                "box_color": {"type": ["string", "null"], "default": "black@0.5"},
                "font_file": {"type": ["string", "null"], "default": None},
                "scale_w": {"type": ["integer", "null"], "default": None, "description": "Target width for image overlay."},
                "overlay_id": {"type": ["string", "null"], "default": None},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "add_filter",
        "description": "Attach a global or per-clip visual/audio filter preset or raw FFmpeg vf/af expression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "target": {"type": "string", "default": "global", "description": "'global' or a clip_id."},
                "preset": {"type": ["string", "null"], "default": None},
                "vf": {"type": ["string", "null"], "default": None},
                "af": {"type": ["string", "null"], "default": None},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "edit_project",
        "description": "Modify an AirV timeline project: remove clip/overlay, reorder video clips, or update canvas settings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "action": {
                    "type": "string",
                    "enum": ["remove_clip", "remove_overlay", "reorder_video", "update_settings", "clear_filters"],
                },
                "item_id": {"type": ["string", "null"], "default": None},
                "order": {"type": "array", "items": {"type": "string"}, "description": "Ordered list of video clip_ids."},
                "settings": {"type": "object", "description": "Keys: width, height, fps, bg_color, sample_rate."},
            },
            "required": ["project_path", "action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_project",
        "description": "Compile an AirV timeline JSON project into an FFmpeg command and render the output file (or dry_run to inspect command).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string"},
                "output_path": {"type": "string"},
                "preset": {"type": "string", "default": "medium", "description": "x264 preset (ultrafast..veryslow)."},
                "crf": {"type": "integer", "default": 20, "description": "Quality 0-51 (lower is better)."},
                "vcodec": {"type": "string", "default": "libx264"},
                "acodec": {"type": "string", "default": "aac"},
                "audio_bitrate": {"type": "string", "default": "192k"},
                "overwrite": {"type": "boolean", "default": True},
                "dry_run": {"type": "boolean", "default": False},
            },
            "required": ["project_path", "output_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "quick_cut",
        "description": "Fast one-shot trim of a media file between start_sec and end_sec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "start_sec": {"type": "number", "default": 0},
                "end_sec": {"type": ["number", "null"], "default": None},
                "reencode": {"type": "boolean", "default": False, "description": "False uses stream copy (fast, keyframe-aligned); True is frame-accurate."},
            },
            "required": ["input_path", "output_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "concat_videos",
        "description": "Concatenate multiple video files in order, optionally normalizing resolution and fps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inputs": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "output_path": {"type": "string"},
                "reencode": {"type": "boolean", "default": True},
                "width": {"type": ["integer", "null"], "default": None},
                "height": {"type": ["integer", "null"], "default": None},
                "fps": {"type": ["number", "null"], "default": None},
            },
            "required": ["inputs", "output_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "resize_aspect",
        "description": "Reframe a video to a target aspect ratio (16:9, 9:16, 1:1, 4:5) or explicit dimensions using pad, blur, crop, or stretch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "aspect": {"type": ["string", "null"], "default": None, "description": "Preset: 16:9, 9:16, 1:1, 4:5."},
                "width": {"type": ["integer", "null"], "default": None},
                "height": {"type": ["integer", "null"], "default": None},
                "mode": {"type": "string", "enum": ["pad", "crop", "blur", "stretch"], "default": "pad"},
            },
            "required": ["input_path", "output_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "change_speed",
        "description": "Change video and audio playback speed (0.25x to 8x) with pitch-preserving audio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "speed": {"type": "number", "description": "Multiplier (>1 faster, <1 slower)."},
                "drop_audio": {"type": "boolean", "default": False},
            },
            "required": ["input_path", "output_path", "speed"],
            "additionalProperties": False,
        },
    },
    {
        "name": "burn_subtitles",
        "description": "Hardcode .srt or .ass subtitles onto a video file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "subtitle_path": {"type": "string"},
                "output_path": {"type": "string"},
                "force_style": {"type": ["string", "null"], "default": None, "description": "ASS force_style override, e.g. 'FontSize=24,PrimaryColour=&H00FFFFFF'."},
            },
            "required": ["input_path", "subtitle_path", "output_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "extract_audio",
        "description": "Extract audio track from a video file (mp3, wav, aac, flac) for speech-to-text or editing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "sample_rate": {"type": "integer", "default": 16000},
                "mono": {"type": "boolean", "default": True},
            },
            "required": ["input_path", "output_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "extract_frames",
        "description": "Extract key frames as PNG/JPG images so vision-capable AI agents can inspect the video.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_dir": {"type": "string"},
                "timestamps": {"type": "array", "items": {"type": "number"}, "description": "Specific timestamps in seconds."},
                "fps": {"type": ["number", "null"], "default": None, "description": "Extract at fixed frames per second."},
                "max_width": {"type": "integer", "default": 1024},
                "format": {"type": "string", "enum": ["jpg", "png"], "default": "jpg"},
            },
            "required": ["input_path", "output_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "contact_sheet",
        "description": "Generate a single tiled preview grid image from a video so AI vision models can inspect an entire video cheaply in one call.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "cols": {"type": "integer", "default": 4},
                "rows": {"type": "integer", "default": 3},
                "tile_width": {"type": "integer", "default": 320},
            },
            "required": ["input_path", "output_path"],
            "additionalProperties": False,
        },
    },
]

TOOL_NAMES = {t["name"] for t in TOOL_DEFS}


def _strip_for_gemini(schema: Any) -> Any:
    """Gemini functionDeclarations use uppercase JSON Schema types and no additionalProperties."""
    if isinstance(schema, list):
        return [_strip_for_gemini(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    nullable = False
    for k, v in schema.items():
        if k in ("additionalProperties", "default"):
            continue
        if k == "type":
            if isinstance(v, list):
                non_null = [t for t in v if t != "null"]
                nullable = "null" in v
                out["type"] = (non_null[0] if non_null else "string").upper()
            else:
                out["type"] = str(v).upper()
        elif k == "properties":
            out["properties"] = {pk: _strip_for_gemini(pv) for pk, pv in v.items()}
        elif k == "items":
            out["items"] = _strip_for_gemini(v)
        else:
            out[k] = v
    if nullable:
        out["nullable"] = True
    return out


def export_schemas(fmt: str = "mcp") -> dict[str, Any] | list[dict[str, Any]]:
    """Export tool definitions in any major LLM / agent protocol format."""
    fmt = fmt.lower()
    if fmt == "mcp":
        return {"tools": TOOL_DEFS}
    if fmt == "openai":
        return [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["inputSchema"],
                },
            }
            for t in TOOL_DEFS
        ]
    if fmt == "anthropic":
        return [
            {
                "name": t["name"],
                "description": t["description"],
                "input_schema": t["inputSchema"],
            }
            for t in TOOL_DEFS
        ]
    if fmt == "gemini":
        return [
            {
                "functionDeclarations": [
                    {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": _strip_for_gemini(t["inputSchema"]),
                    }
                    for t in TOOL_DEFS
                ]
            }
        ]
    if fmt == "openapi":
        paths: dict[str, Any] = {}
        for t in TOOL_DEFS:
            paths[f"/tools/{t['name']}"] = {
                "post": {
                    "operationId": t["name"],
                    "summary": t["description"],
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": t["inputSchema"]}},
                    },
                    "responses": {
                        "200": {
                            "description": "Tool result JSON",
                            "content": {"application/json": {"schema": {"type": "object"}}},
                        }
                    },
                }
            }
        return {
            "openapi": "3.1.0",
            "info": {
                "title": "AirV AI Video Editor API",
                "version": __version__,
                "description": "Universal headless video editing API designed purely for AI agents and neural networks.",
            },
            "paths": paths,
        }
    if fmt == "universal":
        return {
            "name": "airv",
            "version": __version__,
            "description": "AI-native headless video editor — works via MCP stdio, HTTP OpenAPI, CLI JSON, or function-calling.",
            "transports": {
                "mcp_stdio": ["airv", "mcp"],
                "http_openapi": ["airv", "serve", "--port", "8765"],
                "cli_json": ["airv", "call", "<tool_name>", "<json_args>"],
            },
            "tools": TOOL_DEFS,
        }
    raise ValueError(f"Unsupported schema format: {fmt}")
