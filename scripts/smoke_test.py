"""Smoke test the built dist/airv.exe and export universal plugin schemas."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


def main() -> None:
    exe = str(Path("dist") / "airv.exe")

    doc_out = subprocess.check_output([exe, "doctor"], text=True, encoding="utf-8")
    print(doc_out)
    doc = json.loads(doc_out)
    assert doc.get("ready"), "Bundled ffmpeg/ffprobe missing in airv.exe"

    init_msg = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"},
        }
    ) + "\n"
    mcp = subprocess.run(
        [exe, "mcp"],
        input=init_msg,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    print(mcp.stdout)
    resp = json.loads(mcp.stdout.strip())
    assert resp["result"]["serverInfo"]["name"] == "airv"

    out_dir = Path("plugin") / "configs"
    out_dir.mkdir(parents=True, exist_ok=True)
    for fmt, fname in (
        ("openai", "openai_tools.json"),
        ("anthropic", "anthropic_tools.json"),
        ("gemini", "gemini_tools.json"),
        ("openapi", "openapi.json"),
        ("universal", "universal_manifest.json"),
    ):
        data = subprocess.check_output([exe, "schema", "--format", fmt], text=True, encoding="utf-8")
        json.loads(data)
        (out_dir / fname).write_text(data, encoding="utf-8")
    print("Smoke test passed and schemas exported.")


if __name__ == "__main__":
    main()
