"""Unit tests for AirV engine, schema exporters, and MCP stdio server."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from airv import engine, schemas


class AirVTests(unittest.TestCase):
    def test_project_lifecycle_and_dry_run_render(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj_path = str(Path(tmp) / "demo.airv.json")
            out_path = str(Path(tmp) / "out.mp4")

            created = engine.tool_create_project(proj_path, width=1080, height=1920, fps=30)
            self.assertEqual(created["project"]["settings"]["width"], 1080)

            c1 = engine.tool_add_clip(
                proj_path,
                source="intro.mp4",
                in_sec=1.0,
                out_sec=5.0,
                speed=2.0,
                filter_preset="cinematic",
                clip_id="c1",
            )
            self.assertEqual(c1["effective_duration_sec"], 2.0)

            engine.tool_add_clip(proj_path, source="cover.png", duration_sec=3.0, clip_id="c2")
            engine.tool_add_clip(proj_path, source="music.mp3", track="audio", start_sec=0.5, volume=0.4, clip_id="a1")
            engine.tool_add_overlay(proj_path, kind="text", text="Привет мир", start_sec=0.0, end_sec=2.5, overlay_id="t1")
            engine.tool_add_filter(proj_path, target="global", preset="loudnorm")

            engine.tool_edit_project(proj_path, action="reorder_video", order=["c2", "c1"])
            proj = engine.tool_get_project(proj_path)["project"]
            self.assertEqual([c["id"] for c in proj["video_clips"]], ["c2", "c1"])

            dry = engine.tool_render_project(proj_path, out_path, dry_run=True)
            self.assertTrue(dry["dry_run"])
            cmd = dry["command"]
            self.assertIn("-filter_complex", cmd)
            fc = cmd[cmd.index("-filter_complex") + 1]
            self.assertIn("concat=n=2:v=1:a=1", fc)
            self.assertIn("drawtext=", fc)
            self.assertIn("amix=inputs=2", fc)
            self.assertIn("loudnorm=", fc)

    def test_atempo_chain_extreme_speeds(self) -> None:
        self.assertEqual(engine._atempo_chain(4.0), "atempo=2.0,atempo=2")
        self.assertEqual(engine._atempo_chain(0.25), "atempo=0.5,atempo=0.5")

    def test_schema_exports(self) -> None:
        for fmt in ("mcp", "openai", "anthropic", "gemini", "openapi", "universal"):
            exported = schemas.export_schemas(fmt)
            self.assertTrue(exported)
        oa = schemas.export_schemas("openapi")
        self.assertEqual(oa["openapi"], "3.1.0")
        self.assertIn("/tools/render_project", oa["paths"])
        gem = schemas.export_schemas("gemini")
        decls = gem[0]["functionDeclarations"]
        self.assertEqual(len(decls), len(schemas.TOOL_DEFS))
        self.assertEqual(decls[0]["parameters"]["type"], "OBJECT")

    def test_mcp_stdio_handshake_and_tool_call(self) -> None:
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "doctor", "arguments": {}}},
        ]
        stdin_data = "\n".join(json.dumps(r) for r in requests) + "\n"
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve().parent.parent / "main.py"), "mcp"],
            input=stdin_data,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        lines = [json.loads(ln) for ln in proc.stdout.strip().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "airv")
        self.assertEqual(len(lines[1]["result"]["tools"]), len(schemas.TOOL_DEFS))
        self.assertFalse(lines[2]["result"]["isError"])


    def test_activity_feed_and_gui_import(self) -> None:
        import os
        from airv import activity, gui

        with tempfile.TemporaryDirectory() as tmp:
            log_file = str(Path(tmp) / "activity.jsonl")
            old = os.environ.get("AIRV_ACTIVITY_FILE")
            os.environ["AIRV_ACTIVITY_FILE"] = log_file
            try:
                engine.dispatch_tool("doctor", {}, source="mcp")
                events, offset = activity.read_events(0)
                self.assertEqual(len(events), 2)
                self.assertEqual(events[0]["event"], "start")
                self.assertEqual(events[0]["source"], "mcp")
                self.assertEqual(events[1]["event"], "end")
                self.assertTrue(events[1]["ok"])
                self.assertGreater(offset, 0)
                activity.clear_events()
                self.assertEqual(activity.read_events(0)[0], [])
            finally:
                if old is None:
                    os.environ.pop("AIRV_ACTIVITY_FILE", None)
                else:
                    os.environ["AIRV_ACTIVITY_FILE"] = old
        self.assertTrue(callable(gui.run_gui))


if __name__ == "__main__":
    unittest.main()
