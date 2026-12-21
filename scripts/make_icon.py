"""Generate AirV app icon (assets/airv.ico + assets/airv.png) using Python stdlib only.

Style: understated matte graphite pro video-editor badge with flat timeline clips
and a crisp vermilion playhead cut line (no neon gradients or sparkles).
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _encode_png(width: int, height: int, rgba: bytes) -> bytes:
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _sd_rounded_box(px: float, py: float, bx: float, by: float, r: float) -> float:
    dx = abs(px) - bx + r
    dy = abs(py) - by + r
    return math.hypot(max(dx, 0.0), max(dy, 0.0)) + min(max(dx, dy), 0.0) - r


def _blend(dst: list[float], r: float, g: float, b: float, a: float) -> None:
    if a <= 0.0:
        return
    inv = 1.0 - a
    out_a = a + dst[3] * inv
    if out_a <= 1e-6:
        return
    dst[0] = (r * a + dst[0] * dst[3] * inv) / out_a
    dst[1] = (g * a + dst[1] * dst[3] * inv) / out_a
    dst[2] = (b * a + dst[2] * dst[3] * inv) / out_a
    dst[3] = out_a


def _draw_rbox(px: list[float], x: float, y: float, cx: float, cy: float, hw: float, hh: float, r: float, col: tuple[float, float, float], aa: float, alpha: float = 1.0) -> None:
    d = _sd_rounded_box(x - cx, y - cy, hw, hh, r)
    cov = _clamp(0.5 - d / aa) * alpha
    if cov > 0.0:
        _blend(px, col[0], col[1], col[2], cov)


def render_icon(size: int) -> bytes:
    """Render minimal flat pro video-editor icon (graphite + off-white + vermilion playhead)."""
    buf = bytearray(size * size * 4)
    aa = 1.5 / size

    # Palette (linear sRGB normalized)
    bg_top = (0.118, 0.122, 0.141)      # #1E1F24
    bg_bot = (0.078, 0.082, 0.094)      # #141518
    border = (0.205, 0.215, 0.247)      # #34373F
    track_bg = (0.155, 0.162, 0.188)    # #272930
    clip_hi = (0.945, 0.949, 0.957)     # #F1F2F4
    clip_mid = (0.502, 0.525, 0.576)    # #808693
    clip_lo = (0.318, 0.337, 0.380)     # #515661
    red = (0.898, 0.282, 0.302)         # #E5484D

    for y in range(size):
        ny = (y + 0.5) / size * 2.0 - 1.0
        for x in range(size):
            nx = (x + 0.5) / size * 2.0 - 1.0
            px = [0.0, 0.0, 0.0, 0.0]

            d_box = _sd_rounded_box(nx, ny, 0.88, 0.88, 0.34)
            cov_box = _clamp(0.5 - d_box / aa)
            if cov_box > 0.0:
                vt = _clamp((ny + 0.88) / 1.76)
                _blend(px, _lerp(bg_top[0], bg_bot[0], vt), _lerp(bg_top[1], bg_bot[1], vt), _lerp(bg_top[2], bg_bot[2], vt), cov_box)

                # Hairline matte border
                ring = _clamp(1.0 - abs(d_box + 0.022) / (0.018 + aa * 0.5))
                if ring > 0.0:
                    _blend(px, border[0], border[1], border[2], ring * 0.9 * cov_box)

                # Two understated recessed timeline lanes
                _draw_rbox(px, nx, ny, 0.0, -0.22, 0.62, 0.16, 0.06, track_bg, aa)
                _draw_rbox(px, nx, ny, 0.0, 0.22, 0.62, 0.16, 0.06, track_bg, aa)

                # Flat clip blocks arranged like a real NLE splice
                _draw_rbox(px, nx, ny, -0.28, -0.22, 0.32, 0.14, 0.05, clip_hi, aa)
                _draw_rbox(px, nx, ny, 0.35, -0.22, 0.24, 0.14, 0.05, clip_lo, aa)
                _draw_rbox(px, nx, ny, -0.40, 0.22, 0.19, 0.14, 0.05, clip_lo, aa)
                _draw_rbox(px, nx, ny, 0.19, 0.22, 0.40, 0.14, 0.05, clip_mid, aa)

                # Small ruler ticks above top lane (only on >=32px so 16px stays ultra crisp)
                if size >= 32:
                    for tx in (-0.54, -0.36, -0.18, 0.0, 0.18, 0.36, 0.54):
                        th = 0.042 if tx in (-0.54, 0.0, 0.54) else 0.026
                        _draw_rbox(px, nx, ny, tx, -0.52, 0.012, th, 0.008, clip_lo, aa, 0.85)

                # Crisp vermilion playhead cut line + top cap
                ph_x = 0.08
                _draw_rbox(px, nx, ny, ph_x, 0.05, 0.036, 0.53, 0.02, red, aa)
                _draw_rbox(px, nx, ny, ph_x, -0.49, 0.095, 0.075, 0.035, red, aa)

            idx = (y * size + x) * 4
            buf[idx] = int(_clamp(px[0]) * 255 + 0.5)
            buf[idx + 1] = int(_clamp(px[1]) * 255 + 0.5)
            buf[idx + 2] = int(_clamp(px[2]) * 255 + 0.5)
            buf[idx + 3] = int(_clamp(px[3]) * 255 + 0.5)
    return _encode_png(size, size, bytes(buf))


def write_ico(out_ico: Path, png_map: dict[int, bytes]) -> None:
    sizes = sorted(png_map.keys())
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = bytearray()
    blobs = bytearray()
    for sz in sizes:
        data = png_map[sz]
        w_byte = 0 if sz >= 256 else sz
        h_byte = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", w_byte, h_byte, 0, 0, 1, 32, len(data), offset))
        blobs.extend(data)
        offset += len(data)
    out_ico.parent.mkdir(parents=True, exist_ok=True)
    out_ico.write_bytes(header + bytes(entries) + bytes(blobs))


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    sizes = (16, 32, 48, 64, 128, 256)
    png_map = {s: render_icon(s) for s in sizes}
    write_ico(root / "assets" / "airv.ico", png_map)
    (root / "assets" / "airv.png").write_bytes(png_map[256])
    plugin_assets = root / "plugin" / "assets"
    plugin_assets.mkdir(parents=True, exist_ok=True)
    (plugin_assets / "airv.png").write_bytes(png_map[256])
    print("Generated assets/airv.ico, assets/airv.png, plugin/assets/airv.png")


if __name__ == "__main__":
    main()
