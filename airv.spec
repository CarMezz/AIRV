# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

block_cipher = None

binaries = []
vendor_bin = Path("vendor") / "bin"
if vendor_bin.is_dir():
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        candidate = vendor_bin / name
        if candidate.is_file():
            binaries.append((str(candidate), "bin"))

datas = []
ico = Path("assets") / "airv.ico"
if ico.is_file():
    datas.append((str(ico), "assets"))

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        "airv",
        "airv.activity",
        "airv.cli",
        "airv.engine",
        "airv.gui",
        "airv.mcp_server",
        "airv.schemas",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="airv",
    icon=str(ico) if ico.is_file() else None,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
