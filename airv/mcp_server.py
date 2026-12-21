"""Zero-dependency universal MCP stdio server (JSON-RPC 2.0) for AirV."""

from __future__ import annotations

import json
import sys
from typing import Any

from . import __version__
from .engine import AirVError, dispatch_tool
from .schemas import TOOL_DEFS

SUPPORTED_PROTOCOL_VERSION = "2024-11-05"


def _handle_request(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no id and expect no response.
    if msg_id is None:
        return None

    if method == "initialize":
        client_ver = params.get("protocolVersion") or SUPPORTED_PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": client_ver,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "airv", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOL_DEFS}}
    if method == "tools/call":
        name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            data = dispatch_tool(name, arguments, source="mcp")
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except AirVError as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)}, ensure_ascii=False)}],
                    "isError": True,
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": f"Internal error: {exc}"}, ensure_ascii=False)}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def _read_message(stream) -> tuple[dict[str, Any] | None, str]:
    """Read either newline-delimited JSON-RPC (MCP standard) or Content-Length framed JSON-RPC."""
    while True:
        line = stream.readline()
        if not line:
            return None, "jsonl"
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stream.readline()
                if not hdr or hdr.strip() == b"":
                    break
            body = stream.read(length)
            return json.loads(body.decode("utf-8")), "lsp"
        return json.loads(stripped.decode("utf-8")), "jsonl"


def _write_message(stream, payload: dict[str, Any], framing: str) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if framing == "lsp":
        stream.write(f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)
    else:
        stream.write(raw + b"\n")
    stream.flush()


def _open_std_binary(kind: str):
    """Ensure binary stdin/stdout exist even in Windows PyInstaller console=False builds."""
    stream = sys.stdin if kind == "in" else sys.stdout
    if stream is not None and getattr(stream, "buffer", None) is not None:
        return stream.buffer
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        import os

        std_id = -10 if kind == "in" else -11
        handle = ctypes.windll.kernel32.GetStdHandle(std_id)
        if handle and handle != -1:
            mode = "rb" if kind == "in" else "wb"
            flags = os.O_RDONLY if kind == "in" else os.O_WRONLY
            fd = msvcrt.open_osfhandle(handle, flags)
            return os.fdopen(fd, mode, buffering=0)
    raise RuntimeError(f"Standard {kind} stream is unavailable.")


def run_stdio_server() -> int:
    in_buf = _open_std_binary("in")
    out_buf = _open_std_binary("out")
    while True:
        try:
            msg, framing = _read_message(in_buf)
        except Exception as exc:  # noqa: BLE001
            _write_message(
                out_buf,
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}},
                "jsonl",
            )
            continue
        if msg is None:
            return 0
        resp = _handle_request(msg)
        if resp is not None:
            _write_message(out_buf, resp, framing)
