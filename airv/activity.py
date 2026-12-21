"""Shared cross-process activity log so the mini GUI shows what ANY AI transport is doing."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

MAX_EVENTS = 200
_LOCK = threading.Lock()


def activity_file() -> Path:
    override = os.environ.get("AIRV_ACTIVITY_FILE")
    if override:
        return Path(override)
    return Path.home() / ".airv" / "activity.jsonl"


def summarize_args(args: dict[str, Any] | None) -> str:
    if not args:
        return ""
    parts: list[str] = []
    for k, v in list(args.items())[:4]:
        if isinstance(v, str):
            short = Path(v).name if ("/" in v or "\\" in v) else v
            if len(short) > 32:
                short = short[:29] + "..."
            parts.append(f"{k}={short}")
        elif isinstance(v, list):
            parts.append(f"{k}=[{len(v)}]")
        else:
            parts.append(f"{k}={v}")
    return ", ".join(parts)


def emit_event(
    *,
    event: str,
    tool: str,
    source: str,
    call_id: str,
    summary: str = "",
    ok: bool | None = None,
    duration_ms: int | None = None,
    error: str | None = None,
) -> None:
    record: dict[str, Any] = {
        "ts": round(time.time(), 3),
        "event": event,
        "tool": tool,
        "source": source,
        "call_id": call_id,
    }
    if summary:
        record["summary"] = summary
    if ok is not None:
        record["ok"] = ok
    if duration_ms is not None:
        record["duration_ms"] = duration_ms
    if error:
        record["error"] = error[:240]

    path = activity_file()
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _LOCK:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line)
            if path.stat().st_size > 128_000:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                path.write_text("\n".join(lines[-MAX_EVENTS:]) + "\n", encoding="utf-8")
        except OSError:
            pass


def read_events(offset: int = 0) -> tuple[list[dict[str, Any]], int]:
    """Read new JSONL events starting from byte offset."""
    path = activity_file()
    if not path.is_file():
        return [], 0
    try:
        size = path.stat().st_size
        if size < offset:
            offset = 0
        with path.open("rb") as fh:
            fh.seek(offset)
            chunk = fh.read()
            new_offset = fh.tell()
    except OSError:
        return [], offset
    events: list[dict[str, Any]] = []
    for raw in chunk.decode("utf-8", errors="replace").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            events.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return events, new_offset


def clear_events() -> None:
    path = activity_file()
    with _LOCK:
        try:
            if path.is_file():
                path.write_text("", encoding="utf-8")
        except OSError:
            pass
