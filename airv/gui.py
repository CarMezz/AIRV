"""Compact dark Tkinter monitor window for AirV — shows live AI video editing activity."""

from __future__ import annotations

import datetime
import json
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import __version__
from .activity import clear_events, read_events
from .engine import tool_doctor

BG = "#0F131F"
PANEL = "#171D2E"
BORDER = "#26304A"
TEXT = "#E6ECF8"
MUTED = "#8E9BB8"
CYAN = "#22D3EE"
VIOLET = "#A855F7"
GREEN = "#34D399"
RED = "#F87171"
AMBER = "#FBBF24"


def _find_icon_path() -> Path | None:
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass) / "assets")
    roots.append(Path(__file__).resolve().parent.parent / "assets")
    roots.append(Path(sys.executable).resolve().parent / "assets")
    for root in roots:
        cand = root / "airv.ico"
        if cand.is_file():
            return cand
    return None


def _self_command() -> str:
    if getattr(sys, "frozen", False):
        return str(Path(sys.executable).resolve())
    return str(Path(sys.executable).resolve())


def run_gui(host: str = "127.0.0.1", port: int = 8765, make_http_handler=None) -> int:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(f"AirV v{__version__} — AI Video Monitor")
    root.geometry("460x540")
    root.minsize(380, 360)
    root.configure(bg=BG)

    icon_path = _find_icon_path()
    if icon_path:
        try:
            root.iconbitmap(default=str(icon_path))
        except Exception:  # noqa: BLE001
            pass

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("AirV.Horizontal.TProgressbar", troughcolor=PANEL, background=CYAN, bordercolor=BORDER, lightcolor=CYAN, darkcolor=VIOLET)

    # Embedded local HTTP + OpenAPI server so the single exe serves everything immediately.
    http_server: ThreadingHTTPServer | None = None
    http_status_text = f"HTTP: http://{host}:{port}"
    http_ok = False
    if make_http_handler is not None:
        try:
            http_server = ThreadingHTTPServer((host, port), make_http_handler())
            threading.Thread(target=http_server.serve_forever, daemon=True).start()
            http_ok = True
        except OSError as exc:
            http_status_text = f"HTTP off ({exc.strerror or exc})"

    doc = tool_doctor()

    # Header
    header = tk.Frame(root, bg=BG, padx=14, pady=12)
    header.pack(fill="x")

    dot_color = GREEN if doc["ready"] else AMBER
    status_dot = tk.Canvas(header, width=12, height=12, bg=BG, highlightthickness=0)
    status_dot.create_oval(1, 1, 11, 11, fill=dot_color, outline="")
    status_dot.pack(side="left", padx=(0, 8))

    title_lbl = tk.Label(header, text=f"AirV  v{__version__}", font=("Segoe UI Semibold", 13), fg=TEXT, bg=BG)
    title_lbl.pack(side="left")

    badge_txt = "FFmpeg OK" if doc["ready"] else "No FFmpeg"
    badge = tk.Label(header, text=badge_txt, font=("Segoe UI", 9), fg=BG, bg=dot_color, padx=7, pady=2)
    badge.pack(side="right")

    # Current task card
    card = tk.Frame(root, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=10)
    card.pack(fill="x", padx=14, pady=(0, 10))

    now_var = tk.StringVar(value="Idle — waiting for AI commands...")
    sub_var = tk.StringVar(value=f"{http_status_text}   |   MCP: airv.exe mcp")
    stats_var = tk.StringVar(value="Calls: 0   Errors: 0")

    tk.Label(card, textvariable=now_var, font=("Segoe UI Semibold", 10), fg=CYAN, bg=PANEL, anchor="w").pack(fill="x")
    progress = ttk.Progressbar(card, style="AirV.Horizontal.TProgressbar", mode="indeterminate")
    progress.pack(fill="x", pady=(8, 6))
    tk.Label(card, textvariable=sub_var, font=("Consolas", 8), fg=MUTED, bg=PANEL, anchor="w").pack(fill="x")
    tk.Label(card, textvariable=stats_var, font=("Segoe UI", 8), fg=MUTED, bg=PANEL, anchor="w", pady=2).pack(fill="x")

    # Live feed
    log_frame = tk.Frame(root, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
    log_frame.pack(fill="both", expand=True, padx=14, pady=(0, 10))

    scrollbar = tk.Scrollbar(log_frame)
    scrollbar.pack(side="right", fill="y")

    log_box = tk.Text(
        log_frame,
        bg=PANEL,
        fg=TEXT,
        insertbackground=TEXT,
        font=("Consolas", 9),
        relief="flat",
        wrap="word",
        state="disabled",
        padx=8,
        pady=8,
        yscrollcommand=scrollbar.set,
    )
    log_box.pack(side="left", fill="both", expand=True)
    scrollbar.config(command=log_box.yview)

    log_box.tag_config("ts", foreground=MUTED)
    log_box.tag_config("src", foreground=VIOLET)
    log_box.tag_config("tool", foreground=CYAN)
    log_box.tag_config("ok", foreground=GREEN)
    log_box.tag_config("err", foreground=RED)
    log_box.tag_config("dim", foreground=MUTED)

    # Bottom action bar
    bar = tk.Frame(root, bg=BG, padx=14, pady=10)
    bar.pack(fill="x")

    def _btn(parent, text: str, cmd) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=PANEL,
            fg=TEXT,
            activebackground=BORDER,
            activeforeground=CYAN,
            relief="flat",
            bd=0,
            highlightbackground=BORDER,
            highlightthickness=1,
            font=("Segoe UI", 8),
            padx=9,
            pady=5,
            cursor="hand2",
        )

    def _copy_mcp() -> None:
        exe = _self_command()
        if getattr(sys, "frozen", False):
            cfg = {"mcpServers": {"airv": {"command": exe, "args": ["mcp"]}}}
        else:
            main_py = str(Path(__file__).resolve().parent.parent / "main.py")
            cfg = {"mcpServers": {"airv": {"command": exe, "args": [main_py, "mcp"]}}}
        root.clipboard_clear()
        root.clipboard_append(json.dumps(cfg, indent=2))
        now_var.set("Copied MCP config to clipboard")

    def _copy_url() -> None:
        url = f"http://{host}:{port}/openapi.json"
        root.clipboard_clear()
        root.clipboard_append(url)
        now_var.set(f"Copied {url}")

    def _clear() -> None:
        clear_events()
        state["offset"] = 0
        state["calls"] = 0
        state["errors"] = 0
        state["active"].clear()
        stats_var.set("Calls: 0   Errors: 0")
        log_box.config(state="normal")
        log_box.delete("1.0", "end")
        log_box.config(state="disabled")

    top_var = tk.BooleanVar(value=False)

    def _toggle_top() -> None:
        root.attributes("-topmost", top_var.get())

    _btn(bar, "Copy MCP", _copy_mcp).pack(side="left", padx=(0, 6))
    _btn(bar, "Copy OpenAPI", _copy_url).pack(side="left", padx=(0, 6))
    _btn(bar, "Clear", _clear).pack(side="left")

    tk.Checkbutton(
        bar,
        text="On top",
        variable=top_var,
        command=_toggle_top,
        bg=BG,
        fg=MUTED,
        selectcolor=PANEL,
        activebackground=BG,
        activeforeground=TEXT,
        font=("Segoe UI", 8),
    ).pack(side="right")

    state: dict[str, Any] = {
        "offset": 0,
        "calls": 0,
        "errors": 0,
        "active": {},
        "spinning": False,
    }

    def _append(ev: dict[str, Any]) -> None:
        ts = datetime.datetime.fromtimestamp(ev.get("ts", time.time())).strftime("%H:%M:%S")
        src = ev.get("source", "?").upper()
        tool = ev.get("tool", "?")
        kind = ev.get("event", "")
        summary = ev.get("summary", "")

        log_box.config(state="normal")
        log_box.insert("end", f"{ts} ", "ts")
        log_box.insert("end", f"[{src}] ", "src")
        if kind == "start":
            log_box.insert("end", f"▶ {tool}", "tool")
            if summary:
                log_box.insert("end", f"  {summary}", "dim")
            log_box.insert("end", "\n")
        elif ev.get("ok"):
            ms = ev.get("duration_ms", 0)
            log_box.insert("end", f"✓ {tool} ", "ok")
            log_box.insert("end", f"({ms} ms)\n", "dim")
        else:
            err = ev.get("error", "error")
            log_box.insert("end", f"✗ {tool} ", "err")
            log_box.insert("end", f"{err}\n", "err")
        log_box.see("end")
        log_box.config(state="disabled")

    def _poll() -> None:
        events, new_offset = read_events(state["offset"])
        state["offset"] = new_offset
        for ev in events:
            cid = ev.get("call_id", "")
            kind = ev.get("event", "")
            if kind == "start":
                state["calls"] += 1
                state["active"][cid] = ev
                now_var.set(f"Running: {ev.get('tool')} ({ev.get('source', '').upper()})")
            elif kind == "end":
                state["active"].pop(cid, None)
                if not ev.get("ok", True):
                    state["errors"] += 1
            _append(ev)
            stats_var.set(f"Calls: {state['calls']}   Errors: {state['errors']}")

        if state["active"]:
            if not state["spinning"]:
                progress.start(12)
                state["spinning"] = True
        else:
            if state["spinning"]:
                progress.stop()
                state["spinning"] = False
            if events:
                last = events[-1]
                status = "Done" if last.get("ok", True) else "Error"
                now_var.set(f"Idle — last: {status} {last.get('tool', '')}")

        root.after(250, _poll)

    # Seed with current status hint
    if http_ok:
        _append({"ts": time.time(), "event": "end", "source": "gui", "tool": f"ready http://{host}:{port}", "ok": True, "duration_ms": 0})
    _poll()

    def _on_close() -> None:
        if http_server is not None:
            try:
                http_server.shutdown()
            except Exception:  # noqa: BLE001
                pass
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", _on_close)
    root.mainloop()
    return 0
