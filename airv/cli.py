"""CLI + HTTP OpenAPI server entry point for AirV."""

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import __version__
from .engine import AirVError, dispatch_tool, tool_doctor
from .mcp_server import run_stdio_server
from .schemas import TOOL_DEFS, export_schemas


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass


def _make_handler() -> type[BaseHTTPRequestHandler]:
    class AirVHTTPHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            sys.stderr.write(f"[airv-http] {self.address_string()} - {format % args}\n")

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path in ("/", "/health"):
                self._send_json(200, {"status": "ok", "version": __version__, "doctor": tool_doctor()})
            elif path == "/openapi.json":
                self._send_json(200, export_schemas("openapi"))
            elif path == "/tools":
                self._send_json(200, {"tools": TOOL_DEFS})
            else:
                self._send_json(404, {"error": f"Not found: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if not path.startswith("/tools/"):
                self._send_json(404, {"error": f"Not found: {path}"})
                return
            tool_name = path[len("/tools/") :]
            length = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(length) if length else b"{}"
            try:
                args = json.loads(raw.decode("utf-8")) if raw.strip() else {}
                res = dispatch_tool(tool_name, args)
                self._send_json(200, {"ok": True, "result": res})
            except json.JSONDecodeError as exc:
                self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
            except AirVError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"ok": False, "error": f"Internal error: {exc}"})

    return AirVHTTPHandler


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    _configure_stdio_utf8()
    parser = argparse.ArgumentParser(
        prog="airv",
        description="AirV — AI-native headless video editor & universal MCP/OpenAPI plugin.",
    )
    parser.add_argument("--version", action="version", version=f"airv {__version__}")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("mcp", help="Run universal MCP stdio server (JSON-RPC 2.0).")
    sub.add_parser("doctor", help="Check AirV runtime and ffmpeg/ffprobe availability.")
    sub.add_parser("tools", help="List available editing tools as JSON.")

    p_schema = sub.add_parser("schema", help="Export tool schemas for any LLM format.")
    p_schema.add_argument(
        "--format",
        choices=["mcp", "openai", "anthropic", "gemini", "openapi", "universal"],
        default="universal",
    )

    p_call = sub.add_parser("call", help="Execute a single tool with JSON arguments.")
    p_call.add_argument("tool", help="Tool name (e.g. probe, create_project, render_project).")
    p_call.add_argument("args", nargs="?", default="{}", help="JSON object string (or '-' to read stdin).")

    p_serve = sub.add_parser("serve", help="Run local HTTP REST + OpenAPI 3.1 server.")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)

    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    try:
        if args.command == "mcp":
            return run_stdio_server()
        if args.command == "doctor":
            _print_json(tool_doctor())
            return 0
        if args.command == "tools":
            _print_json({"tools": TOOL_DEFS})
            return 0
        if args.command == "schema":
            _print_json(export_schemas(args.format))
            return 0
        if args.command == "call":
            raw = sys.stdin.read() if args.args == "-" else args.args
            payload = json.loads(raw) if raw.strip() else {}
            _print_json({"ok": True, "result": dispatch_tool(args.tool, payload)})
            return 0
        if args.command == "serve":
            server = ThreadingHTTPServer((args.host, args.port), _make_handler())
            sys.stderr.write(f"AirV HTTP/OpenAPI server listening on http://{args.host}:{args.port}\n")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                return 0
    except AirVError as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 1
    except json.JSONDecodeError as exc:
        _print_json({"ok": False, "error": f"Invalid JSON arguments: {exc}"})
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
