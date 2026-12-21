"""Core FFmpeg-backed non-destructive video editing engine for AirV."""

from __future__ import annotations

import json
import math
import os
import platform
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

from . import __version__

VIDEO_FILTER_PRESETS: dict[str, str] = {
    "grayscale": "hue=s=0",
    "sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
    "cinematic": "eq=contrast=1.15:saturation=0.9:brightness=-0.03,colorbalance=rs=0.04:bs=0.06",
    "warm": "eq=saturation=1.1,colorbalance=rs=0.08:gs=0.03:bs=-0.06",
    "cool": "eq=saturation=1.05,colorbalance=rs=-0.06:gs=0.02:bs=0.08",
    "vivid": "eq=contrast=1.1:saturation=1.35",
    "blur": "boxblur=6:1",
    "sharpen": "unsharp=5:5:1.0:5:5:0.0",
    "hflip": "hflip",
    "vflip": "vflip",
}

AUDIO_FILTER_PRESETS: dict[str, str] = {
    "loudnorm": "loudnorm=I=-16:TP=-1.5:LRA=11",
    "denoise": "afftdn=nf=-25",
}

ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}


class AirVError(RuntimeError):
    """Structured engine error returned cleanly to AI agents."""


def find_binary(name: str) -> str | None:
    """Locate ffmpeg/ffprobe: env override -> PyInstaller bundle -> next to exe -> PATH."""
    env_key = f"AIRV_{name.upper()}"
    if os.environ.get(env_key):
        cand = Path(os.environ[env_key])
        if cand.is_file():
            return str(cand)

    exe_name = f"{name}.exe" if os.name == "nt" else name
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass) / "bin")
        roots.append(Path(meipass))
    roots.append(Path(sys.executable).resolve().parent / "bin")
    roots.append(Path(sys.executable).resolve().parent)
    roots.append(Path(__file__).resolve().parent.parent / "vendor" / "bin")

    for root in roots:
        cand = root / exe_name
        if cand.is_file():
            return str(cand)
    return shutil.which(name)


def _require_binary(name: str) -> str:
    path = find_binary(name)
    if not path:
        raise AirVError(
            f"{name} not found. Install FFmpeg on PATH, set AIRV_{name.upper()}, "
            f"or use the standalone GitHub Actions airv.exe release."
        )
    return path


def _run(cmd: list[str], capture: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-1500:]
        raise AirVError(f"Command failed ({proc.returncode}): {' '.join(cmd[:6])} ...\n{tail}")
    return proc


def _escape_filter_value(value: str) -> str:
    """Escape a string or file path for FFmpeg filtergraph arguments."""
    return (
        value.replace("\\", "/")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
        .replace("%", "\\%")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def _escape_drawtext(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace("\n", "\\n")
    )


def _atempo_chain(speed: float) -> str:
    """Build chained atempo filters because each atempo accepts only [0.5, 2.0]."""
    if speed <= 0:
        raise AirVError("speed must be > 0")
    parts: list[str] = []
    remaining = float(speed)
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    if abs(remaining - 1.0) > 1e-4 or not parts:
        parts.append(f"atempo={remaining:.6f}".rstrip("0").rstrip("."))
    return ",".join(parts)


def _parse_fps(rate_str: str | None) -> float | None:
    if not rate_str or rate_str == "0/0":
        return None
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 3) if d else None
        except ValueError:
            return None
    try:
        return round(float(rate_str), 3)
    except ValueError:
        return None


def _ensure_parent(path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load_project(project_path: str) -> dict[str, Any]:
    p = Path(project_path)
    if not p.is_file():
        raise AirVError(f"Project file not found: {project_path}")
    return json.loads(p.read_text(encoding="utf-8"))


def _save_project(project_path: str, data: dict[str, Any]) -> Path:
    p = _ensure_parent(project_path)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------


def tool_doctor() -> dict[str, Any]:
    ffmpeg = find_binary("ffmpeg")
    ffprobe = find_binary("ffprobe")
    ffmpeg_ver = None
    if ffmpeg:
        res = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, check=False)
        ffmpeg_ver = res.stdout.splitlines()[0] if res.stdout else None
    return {
        "airv_version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "frozen": bool(getattr(sys, "frozen", False)),
        "ffmpeg": ffmpeg,
        "ffmpeg_version": ffmpeg_ver,
        "ffprobe": ffprobe,
        "ready": bool(ffmpeg and ffprobe),
    }


def tool_probe(path: str) -> dict[str, Any]:
    src = Path(path)
    if not src.is_file():
        raise AirVError(f"Media file not found: {path}")
    ffprobe = _require_binary("ffprobe")
    proc = _run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(src)]
    )
    raw = json.loads(proc.stdout)
    fmt = raw.get("format", {})
    streams = raw.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "path": str(src),
        "format": fmt.get("format_name"),
        "duration_sec": round(float(fmt["duration"]), 4) if fmt.get("duration") else None,
        "size_bytes": int(fmt["size"]) if fmt.get("size") else src.stat().st_size,
        "bit_rate": int(fmt["bit_rate"]) if fmt.get("bit_rate") else None,
        "video": (
            {
                "codec": v.get("codec_name"),
                "width": v.get("width"),
                "height": v.get("height"),
                "fps": _parse_fps(v.get("avg_frame_rate") or v.get("r_frame_rate")),
                "pix_fmt": v.get("pix_fmt"),
            }
            if v
            else None
        ),
        "audio": (
            {
                "codec": a.get("codec_name"),
                "channels": a.get("channels"),
                "sample_rate": int(a["sample_rate"]) if a.get("sample_rate") else None,
            }
            if a
            else None
        ),
    }


def _safe_probe_duration_and_audio(path: str) -> tuple[float | None, bool]:
    if Path(path).suffix.lower() in IMAGE_EXTS:
        return None, False
    try:
        info = tool_probe(path)
        return info.get("duration_sec"), bool(info.get("audio"))
    except AirVError:
        return None, True


def tool_create_project(
    project_path: str,
    width: int = 1920,
    height: int = 1080,
    fps: float = 30,
    bg_color: str = "black",
    sample_rate: int = 48000,
) -> dict[str, Any]:
    data = {
        "airv_version": __version__,
        "settings": {
            "width": int(width),
            "height": int(height),
            "fps": float(fps),
            "bg_color": bg_color,
            "sample_rate": int(sample_rate),
        },
        "video_clips": [],
        "audio_clips": [],
        "overlays": [],
        "global_filters": [],
    }
    p = _save_project(project_path, data)
    return {"project_path": str(p), "project": data}


def tool_get_project(project_path: str) -> dict[str, Any]:
    return {"project_path": project_path, "project": _load_project(project_path)}


def _clip_effective_duration(clip: dict[str, Any]) -> float:
    if clip.get("duration_sec") is not None:
        raw = float(clip["duration_sec"])
    elif clip.get("out_sec") is not None:
        raw = max(0.0, float(clip["out_sec"]) - float(clip.get("in_sec", 0.0)))
    elif clip.get("probed_duration_sec") is not None:
        raw = max(0.0, float(clip["probed_duration_sec"]) - float(clip.get("in_sec", 0.0)))
    else:
        return 0.0
    speed = max(0.05, float(clip.get("speed", 1.0)))
    return round(raw / speed, 4)


def tool_add_clip(
    project_path: str,
    source: str,
    track: str = "video",
    in_sec: float = 0.0,
    out_sec: float | None = None,
    duration_sec: float | None = None,
    start_sec: float | None = None,
    speed: float = 1.0,
    volume: float = 1.0,
    fade_in: float = 0.0,
    fade_out: float = 0.0,
    fit: str = "contain",
    filter_preset: str | None = None,
    custom_vf: str | None = None,
    custom_af: str | None = None,
    clip_id: str | None = None,
) -> dict[str, Any]:
    proj = _load_project(project_path)
    if speed <= 0 or speed > 8:
        raise AirVError("speed must be in (0, 8]")
    if track not in ("video", "audio"):
        raise AirVError("track must be 'video' or 'audio'")
    if fit not in ("contain", "cover", "stretch"):
        raise AirVError("fit must be 'contain', 'cover', or 'stretch'")
    is_image = Path(source).suffix.lower() in IMAGE_EXTS
    probed_dur, has_audio = _safe_probe_duration_and_audio(source)
    if is_image and duration_sec is None:
        duration_sec = 3.0

    cid = clip_id or f"{track[0]}_{uuid.uuid4().hex[:8]}"
    clip: dict[str, Any] = {
        "id": cid,
        "source": str(source),
        "is_image": is_image,
        "has_audio": False if is_image else has_audio,
        "in_sec": float(in_sec),
        "out_sec": float(out_sec) if out_sec is not None else None,
        "duration_sec": float(duration_sec) if duration_sec is not None else None,
        "probed_duration_sec": probed_dur,
        "speed": float(speed),
        "volume": float(volume),
        "fade_in": float(fade_in),
        "fade_out": float(fade_out),
        "fit": fit,
        "filters": [],
    }
    if filter_preset:
        clip["filters"].append({"preset": filter_preset})
    if custom_vf:
        clip["filters"].append({"vf": custom_vf})
    if custom_af:
        clip["filters"].append({"af": custom_af})

    if track == "video":
        proj["video_clips"].append(clip)
    else:
        if start_sec is None:
            cursor = sum(_clip_effective_duration(c) for c in proj["audio_clips"])
            start_sec = round(cursor, 4)
        clip["start_sec"] = float(start_sec)
        proj["audio_clips"].append(clip)

    _save_project(project_path, proj)
    return {
        "project_path": project_path,
        "added_clip": clip,
        "effective_duration_sec": _clip_effective_duration(clip),
    }


def tool_add_overlay(
    project_path: str,
    kind: str = "text",
    text: str | None = None,
    source: str | None = None,
    start_sec: float = 0.0,
    end_sec: float | None = None,
    x: str = "(w-text_w)/2",
    y: str = "h-text_h-48",
    font_size: int = 48,
    color: str = "white",
    box_color: str | None = "black@0.5",
    font_file: str | None = None,
    scale_w: int | None = None,
    overlay_id: str | None = None,
) -> dict[str, Any]:
    proj = _load_project(project_path)
    if kind == "text" and not text:
        raise AirVError("text is required when kind='text'")
    if kind == "image" and not source:
        raise AirVError("source is required when kind='image'")
    oid = overlay_id or f"ov_{uuid.uuid4().hex[:8]}"
    ov = {
        "id": oid,
        "kind": kind,
        "text": text,
        "source": source,
        "start_sec": float(start_sec),
        "end_sec": float(end_sec) if end_sec is not None else None,
        "x": str(x),
        "y": str(y),
        "font_size": int(font_size),
        "color": color,
        "box_color": box_color,
        "font_file": font_file,
        "scale_w": int(scale_w) if scale_w else None,
    }
    proj["overlays"].append(ov)
    _save_project(project_path, proj)
    return {"project_path": project_path, "added_overlay": ov}


def tool_add_filter(
    project_path: str,
    target: str = "global",
    preset: str | None = None,
    vf: str | None = None,
    af: str | None = None,
) -> dict[str, Any]:
    if not any([preset, vf, af]):
        raise AirVError("Provide at least one of preset, vf, or af.")
    if preset and preset not in VIDEO_FILTER_PRESETS and preset not in AUDIO_FILTER_PRESETS:
        valid = sorted({*VIDEO_FILTER_PRESETS, *AUDIO_FILTER_PRESETS})
        raise AirVError(f"Unknown preset '{preset}'. Valid: {valid}")
    proj = _load_project(project_path)
    entry = {k: v for k, v in {"preset": preset, "vf": vf, "af": af}.items() if v}
    if target == "global":
        proj["global_filters"].append(entry)
    else:
        found = next(
            (c for c in proj["video_clips"] + proj["audio_clips"] if c["id"] == target),
            None,
        )
        if not found:
            raise AirVError(f"Clip id not found: {target}")
        found.setdefault("filters", []).append(entry)
    _save_project(project_path, proj)
    return {"project_path": project_path, "target": target, "added_filter": entry}


def tool_edit_project(
    project_path: str,
    action: str,
    item_id: str | None = None,
    order: list[str] | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    proj = _load_project(project_path)
    if action == "remove_clip":
        if not item_id:
            raise AirVError("item_id is required")
        before = len(proj["video_clips"]) + len(proj["audio_clips"])
        proj["video_clips"] = [c for c in proj["video_clips"] if c["id"] != item_id]
        proj["audio_clips"] = [c for c in proj["audio_clips"] if c["id"] != item_id]
        if len(proj["video_clips"]) + len(proj["audio_clips"]) == before:
            raise AirVError(f"Clip id not found: {item_id}")
    elif action == "remove_overlay":
        if not item_id:
            raise AirVError("item_id is required")
        before = len(proj["overlays"])
        proj["overlays"] = [o for o in proj["overlays"] if o["id"] != item_id]
        if len(proj["overlays"]) == before:
            raise AirVError(f"Overlay id not found: {item_id}")
    elif action == "reorder_video":
        if not order:
            raise AirVError("order list is required")
        by_id = {c["id"]: c for c in proj["video_clips"]}
        missing = [cid for cid in order if cid not in by_id]
        if missing:
            raise AirVError(f"Unknown video clip ids: {missing}")
        remaining = [c for c in proj["video_clips"] if c["id"] not in set(order)]
        proj["video_clips"] = [by_id[cid] for cid in order] + remaining
    elif action == "update_settings":
        if not settings:
            raise AirVError("settings dict is required")
        allowed = {"width", "height", "fps", "bg_color", "sample_rate"}
        for k, v in settings.items():
            if k in allowed:
                proj["settings"][k] = v
    elif action == "clear_filters":
        if not item_id or item_id == "global":
            proj["global_filters"] = []
        else:
            found = next(
                (c for c in proj["video_clips"] + proj["audio_clips"] if c["id"] == item_id),
                None,
            )
            if not found:
                raise AirVError(f"Clip id not found: {item_id}")
            found["filters"] = []
    else:
        raise AirVError(f"Unknown action: {action}")
    _save_project(project_path, proj)
    return {"project_path": project_path, "action": action, "project": proj}


def _expand_filters(filters: list[dict[str, Any]], kind: str) -> list[str]:
    out: list[str] = []
    presets = VIDEO_FILTER_PRESETS if kind == "vf" else AUDIO_FILTER_PRESETS
    for f in filters:
        p = f.get("preset")
        if p and p in presets:
            out.append(presets[p])
        if f.get(kind):
            out.append(f[kind])
    return out


def build_render_command(
    proj: dict[str, Any],
    output_path: str,
    ffmpeg_bin: str = "ffmpeg",
    preset: str = "medium",
    crf: int = 20,
    vcodec: str = "libx264",
    acodec: str = "aac",
    audio_bitrate: str = "192k",
    overwrite: bool = True,
) -> list[str]:
    """Compile a declarative AirV project dict into an FFmpeg CLI command."""
    s = proj["settings"]
    w, h = int(s["width"]), int(s["height"])
    fps = float(s["fps"])
    bg = s.get("bg_color", "black")
    sr = int(s.get("sample_rate", 48000))
    vclips: list[dict[str, Any]] = proj.get("video_clips", [])
    aclips: list[dict[str, Any]] = proj.get("audio_clips", [])
    overlays: list[dict[str, Any]] = proj.get("overlays", [])

    if not vclips:
        raise AirVError("Project has no video_clips to render.")

    cmd: list[str] = [ffmpeg_bin, "-hide_banner", "-y" if overwrite else "-n"]
    input_idx = 0
    filter_parts: list[str] = []
    v_labels: list[str] = []
    a_labels: list[str] = []

    for i, clip in enumerate(vclips):
        is_img = bool(clip.get("is_image"))
        dur = clip.get("duration_sec")
        in_sec = float(clip.get("in_sec", 0.0))
        out_sec = clip.get("out_sec")
        speed = float(clip.get("speed", 1.0))

        if is_img:
            img_dur = float(dur or 3.0)
            cmd += ["-loop", "1", "-t", f"{img_dur:.4f}", "-i", clip["source"]]
            raw_dur = img_dur
        else:
            if in_sec > 0:
                cmd += ["-ss", f"{in_sec:.4f}"]
            if out_sec is not None:
                cmd += ["-t", f"{max(0.01, float(out_sec) - in_sec):.4f}"]
            elif dur is not None:
                cmd += ["-t", f"{float(dur):.4f}"]
            cmd += ["-i", clip["source"]]
            raw_dur = (
                float(out_sec) - in_sec
                if out_sec is not None
                else float(dur or clip.get("probed_duration_sec") or 0.0)
            )

        idx = input_idx
        input_idx += 1

        vf: list[str] = []
        fit = clip.get("fit", "contain")
        if fit == "contain":
            vf.append(
                f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={bg}"
            )
        elif fit == "cover":
            vf.append(f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}")
        else:
            vf.append(f"scale={w}:{h}")

        vf.append(f"fps={fps:g}")
        if abs(speed - 1.0) > 1e-4:
            vf.append(f"setpts=PTS/{speed:.6f}")
        vf.extend(_expand_filters(clip.get("filters", []), "vf"))

        eff_dur = raw_dur / speed if raw_dur > 0 else 0.0
        fade_in = float(clip.get("fade_in", 0.0))
        fade_out = float(clip.get("fade_out", 0.0))
        if fade_in > 0:
            vf.append(f"fade=t=in:st=0:d={fade_in:.4f}")
        if fade_out > 0 and eff_dur > fade_out:
            vf.append(f"fade=t=out:st={eff_dur - fade_out:.4f}:d={fade_out:.4f}")
        vf.append("format=yuv420p")

        vlab = f"v{i}"
        filter_parts.append(f"[{idx}:v]{','.join(vf)}[{vlab}]")
        v_labels.append(f"[{vlab}]")

        # Audio stream (or matching silence so concat stays A/V synced)
        alab = f"a{i}"
        if not is_img and clip.get("has_audio", True):
            af: list[str] = [f"aresample={sr}", "aformat=channel_layouts=stereo"]
            if abs(speed - 1.0) > 1e-4:
                af.append(_atempo_chain(speed))
            vol = float(clip.get("volume", 1.0))
            if abs(vol - 1.0) > 1e-4:
                af.append(f"volume={vol:.4f}")
            af.extend(_expand_filters(clip.get("filters", []), "af"))
            if fade_in > 0:
                af.append(f"afade=t=in:st=0:d={fade_in:.4f}")
            if fade_out > 0 and eff_dur > fade_out:
                af.append(f"afade=t=out:st={eff_dur - fade_out:.4f}:d={fade_out:.4f}")
            filter_parts.append(f"[{idx}:a]{','.join(af)}[{alab}]")
        else:
            sil_dur = max(0.01, eff_dur or 3.0)
            filter_parts.append(
                f"anullsrc=r={sr}:cl=stereo,atrim=duration={sil_dur:.4f},asetpts=PTS-STARTPTS[{alab}]"
            )
        a_labels.append(f"[{alab}]")

    # Concat video + audio pairs
    concat_in = "".join(f"{v}{a}" for v, a in zip(v_labels, a_labels))
    filter_parts.append(f"{concat_in}concat=n={len(vclips)}:v=1:a=1[vcat][acat]")
    cur_v = "vcat"
    cur_a = "acat"

    # Global video filters
    g_vf = _expand_filters(proj.get("global_filters", []), "vf")
    if g_vf:
        filter_parts.append(f"[{cur_v}]{','.join(g_vf)}[vgf]")
        cur_v = "vgf"

    # Overlays (image PiP + text drawtext)
    for k, ov in enumerate(overlays):
        start = float(ov.get("start_sec", 0.0))
        end = ov.get("end_sec")
        enable = (
            f"between(t\\,{start:.4f}\\,{float(end):.4f})"
            if end is not None
            else f"gte(t\\,{start:.4f})"
        )
        next_v = f"vov{k}"
        if ov.get("kind") == "image":
            cmd += ["-i", ov["source"]]
            ov_idx = input_idx
            input_idx += 1
            src_lab = f"ovsrc{k}"
            if ov.get("scale_w"):
                filter_parts.append(f"[{ov_idx}:v]scale={int(ov['scale_w'])}:-1[{src_lab}]")
            else:
                filter_parts.append(f"[{ov_idx}:v]null[{src_lab}]")
            filter_parts.append(
                f"[{cur_v}][{src_lab}]overlay=x={ov.get('x', '20')}:y={ov.get('y', '20')}:enable='{enable}'[{next_v}]"
            )
        else:
            txt = _escape_drawtext(str(ov.get("text", "")))
            parts = [
                f"text='{txt}'",
                f"fontsize={int(ov.get('font_size', 48))}",
                f"fontcolor={ov.get('color', 'white')}",
                f"x={ov.get('x', '(w-text_w)/2')}",
                f"y={ov.get('y', 'h-text_h-48')}",
                f"enable='{enable}'",
            ]
            if ov.get("box_color"):
                parts.extend(["box=1", f"boxcolor={ov['box_color']}", "boxborderw=10"])
            if ov.get("font_file"):
                parts.append(f"fontfile='{_escape_filter_value(ov['font_file'])}'")
            filter_parts.append(f"[{cur_v}]drawtext={':'.join(parts)}[{next_v}]")
        cur_v = next_v

    # Extra audio track mixing
    extra_a_labels: list[str] = []
    for j, aclip in enumerate(aclips):
        in_sec = float(aclip.get("in_sec", 0.0))
        if in_sec > 0:
            cmd += ["-ss", f"{in_sec:.4f}"]
        if aclip.get("out_sec") is not None:
            cmd += ["-t", f"{max(0.01, float(aclip['out_sec']) - in_sec):.4f}"]
        elif aclip.get("duration_sec") is not None:
            cmd += ["-t", f"{float(aclip['duration_sec']):.4f}"]
        cmd += ["-i", aclip["source"]]
        aidx = input_idx
        input_idx += 1

        af = [f"aresample={sr}", "aformat=channel_layouts=stereo"]
        speed = float(aclip.get("speed", 1.0))
        if abs(speed - 1.0) > 1e-4:
            af.append(_atempo_chain(speed))
        vol = float(aclip.get("volume", 1.0))
        if abs(vol - 1.0) > 1e-4:
            af.append(f"volume={vol:.4f}")
        af.extend(_expand_filters(aclip.get("filters", []), "af"))
        delay_ms = max(0, int(round(float(aclip.get("start_sec", 0.0)) * 1000)))
        if delay_ms > 0:
            af.append(f"adelay={delay_ms}|{delay_ms}")
        elab = f"ax{j}"
        filter_parts.append(f"[{aidx}:a]{','.join(af)}[{elab}]")
        extra_a_labels.append(f"[{elab}]")

    if extra_a_labels:
        mix_in = f"[{cur_a}]" + "".join(extra_a_labels)
        filter_parts.append(
            f"{mix_in}amix=inputs={1 + len(extra_a_labels)}:duration=first:dropout_transition=2[amixout]"
        )
        cur_a = "amixout"

    # Global audio filters
    g_af = _expand_filters(proj.get("global_filters", []), "af")
    if g_af:
        filter_parts.append(f"[{cur_a}]{','.join(g_af)}[agf]")
        cur_a = "agf"

    filter_complex = ";".join(filter_parts)
    cmd += [
        "-filter_complex",
        filter_complex,
        "-map",
        f"[{cur_v}]",
        "-map",
        f"[{cur_a}]",
        "-c:v",
        vcodec,
        "-preset",
        preset,
        "-crf",
        str(int(crf)),
        "-c:a",
        acodec,
        "-b:a",
        audio_bitrate,
        "-movflags",
        "+faststart",
        output_path,
    ]
    return cmd


def tool_render_project(
    project_path: str,
    output_path: str,
    preset: str = "medium",
    crf: int = 20,
    vcodec: str = "libx264",
    acodec: str = "aac",
    audio_bitrate: str = "192k",
    overwrite: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    proj = _load_project(project_path)
    ffmpeg_bin = "ffmpeg" if dry_run else _require_binary("ffmpeg")
    out = Path(output_path)
    cmd = build_render_command(
        proj,
        str(out),
        ffmpeg_bin=ffmpeg_bin,
        preset=preset,
        crf=crf,
        vcodec=vcodec,
        acodec=acodec,
        audio_bitrate=audio_bitrate,
        overwrite=overwrite,
    )
    if dry_run:
        return {"dry_run": True, "command": cmd, "output_path": str(out)}
    _ensure_parent(out)
    _run(cmd)
    info = tool_probe(str(out)) if find_binary("ffprobe") else {"path": str(out)}
    return {"output_path": str(out), "command": cmd, "probe": info}


def tool_quick_cut(
    input_path: str,
    output_path: str,
    start_sec: float = 0.0,
    end_sec: float | None = None,
    reencode: bool = False,
) -> dict[str, Any]:
    ffmpeg = _require_binary("ffmpeg")
    out = _ensure_parent(output_path)
    cmd = [ffmpeg, "-hide_banner", "-y"]
    if start_sec > 0:
        cmd += ["-ss", f"{start_sec:.4f}"]
    cmd += ["-i", input_path]
    if end_sec is not None:
        dur = end_sec - start_sec
        if dur <= 0:
            raise AirVError("end_sec must be greater than start_sec")
        cmd += ["-t", f"{dur:.4f}"]
    if reencode:
        cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "aac", "-movflags", "+faststart"]
    else:
        cmd += ["-c", "copy", "-avoid_negative_ts", "make_zero"]
    cmd.append(str(out))
    _run(cmd)
    return {"output_path": str(out), "reencode": reencode}


def tool_concat_videos(
    inputs: list[str],
    output_path: str,
    reencode: bool = True,
    width: int | None = None,
    height: int | None = None,
    fps: float | None = None,
) -> dict[str, Any]:
    if not inputs:
        raise AirVError("inputs must be non-empty")
    out = _ensure_parent(output_path)
    if not reencode:
        ffmpeg = _require_binary("ffmpeg")
        list_file = out.with_suffix(".concat.txt")
        lines = ["file '" + str(Path(p).resolve()).replace("'", "'\\''") + "'" for p in inputs]
        list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            _run([ffmpeg, "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out)])
        finally:
            list_file.unlink(missing_ok=True)
        return {"output_path": str(out), "count": len(inputs), "reencode": False}

    # Re-encode via temporary project dict (reuses robust A/V-synced render engine)
    if not width or not height or not fps:
        first = tool_probe(inputs[0])
        v = first.get("video") or {}
        width = width or v.get("width") or 1920
        height = height or v.get("height") or 1080
        fps = fps or v.get("fps") or 30
    proj: dict[str, Any] = {
        "settings": {"width": int(width), "height": int(height), "fps": float(fps), "bg_color": "black", "sample_rate": 48000},
        "video_clips": [],
        "audio_clips": [],
        "overlays": [],
        "global_filters": [],
    }
    for i, src in enumerate(inputs):
        dur, has_audio = _safe_probe_duration_and_audio(src)
        proj["video_clips"].append(
            {
                "id": f"c_{i}",
                "source": src,
                "is_image": Path(src).suffix.lower() in IMAGE_EXTS,
                "has_audio": has_audio,
                "in_sec": 0.0,
                "out_sec": None,
                "duration_sec": 3.0 if Path(src).suffix.lower() in IMAGE_EXTS else None,
                "probed_duration_sec": dur,
                "speed": 1.0,
                "volume": 1.0,
                "fade_in": 0.0,
                "fade_out": 0.0,
                "fit": "contain",
                "filters": [],
            }
        )
    cmd = build_render_command(proj, str(out), ffmpeg_bin=_require_binary("ffmpeg"))
    _run(cmd)
    return {"output_path": str(out), "count": len(inputs), "reencode": True}


def tool_resize_aspect(
    input_path: str,
    output_path: str,
    aspect: str | None = None,
    width: int | None = None,
    height: int | None = None,
    mode: str = "pad",
) -> dict[str, Any]:
    if aspect:
        if aspect not in ASPECT_PRESETS:
            raise AirVError(f"Unknown aspect '{aspect}'. Valid: {sorted(ASPECT_PRESETS)}")
        width, height = ASPECT_PRESETS[aspect]
    if not width or not height:
        raise AirVError("Specify aspect (e.g. '9:16') or both width and height.")
    w, h = int(width), int(height)
    ffmpeg = _require_binary("ffmpeg")
    out = _ensure_parent(output_path)

    if mode == "pad":
        vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,format=yuv420p"
        cmd = [ffmpeg, "-hide_banner", "-y", "-i", input_path, "-vf", vf]
    elif mode == "crop":
        vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=yuv420p"
        cmd = [ffmpeg, "-hide_banner", "-y", "-i", input_path, "-vf", vf]
    elif mode == "stretch":
        vf = f"scale={w}:{h},format=yuv420p"
        cmd = [ffmpeg, "-hide_banner", "-y", "-i", input_path, "-vf", vf]
    elif mode == "blur":
        fc = (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=20:5[bgb];"
            f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]"
        )
        cmd = [ffmpeg, "-hide_banner", "-y", "-i", input_path, "-filter_complex", fc, "-map", "[v]", "-map", "0:a?"]
    else:
        raise AirVError(f"Unknown mode: {mode}")

    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "copy", "-movflags", "+faststart", str(out)]
    _run(cmd)
    return {"output_path": str(out), "width": w, "height": h, "mode": mode}


def tool_change_speed(
    input_path: str,
    output_path: str,
    speed: float,
    drop_audio: bool = False,
) -> dict[str, Any]:
    if speed < 0.25 or speed > 8.0:
        raise AirVError("speed must be between 0.25 and 8.0")
    ffmpeg = _require_binary("ffmpeg")
    out = _ensure_parent(output_path)
    _, has_audio = _safe_probe_duration_and_audio(input_path)
    vf = f"setpts=PTS/{speed:.6f},format=yuv420p"
    cmd = [ffmpeg, "-hide_banner", "-y", "-i", input_path, "-vf", vf]
    if drop_audio or not has_audio:
        cmd += ["-an"]
    else:
        cmd += ["-af", _atempo_chain(speed), "-c:a", "aac"]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-movflags", "+faststart", str(out)]
    _run(cmd)
    return {"output_path": str(out), "speed": speed}


def tool_burn_subtitles(
    input_path: str,
    subtitle_path: str,
    output_path: str,
    force_style: str | None = None,
) -> dict[str, Any]:
    ffmpeg = _require_binary("ffmpeg")
    out = _ensure_parent(output_path)
    sub_esc = _escape_filter_value(str(Path(subtitle_path).resolve()))
    vf = f"subtitles='{sub_esc}'"
    if force_style:
        vf += f":force_style='{_escape_filter_value(force_style)}'"
    cmd = [
        ffmpeg, "-hide_banner", "-y", "-i", input_path,
        "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-c:a", "copy", "-movflags", "+faststart", str(out),
    ]
    _run(cmd)
    return {"output_path": str(out), "subtitle_path": subtitle_path}


def tool_extract_audio(
    input_path: str,
    output_path: str,
    sample_rate: int = 16000,
    mono: bool = True,
) -> dict[str, Any]:
    ffmpeg = _require_binary("ffmpeg")
    out = _ensure_parent(output_path)
    cmd = [ffmpeg, "-hide_banner", "-y", "-i", input_path, "-vn", "-ar", str(int(sample_rate))]
    if mono:
        cmd += ["-ac", "1"]
    cmd.append(str(out))
    _run(cmd)
    return {"output_path": str(out), "sample_rate": sample_rate, "mono": mono}


def tool_extract_frames(
    input_path: str,
    output_dir: str,
    timestamps: list[float] | None = None,
    fps: float | None = None,
    max_width: int = 1024,
    format: str = "jpg",
) -> dict[str, Any]:
    ffmpeg = _require_binary("ffmpeg")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = "png" if format == "png" else "jpg"
    scale = f"scale='min({int(max_width)},iw)':-1"
    files: list[str] = []

    if timestamps:
        for i, ts in enumerate(timestamps):
            target = out_dir / f"frame_{i:04d}_{float(ts):.2f}s.{ext}"
            _run([ffmpeg, "-hide_banner", "-y", "-ss", f"{float(ts):.4f}", "-i", input_path, "-frames:v", "1", "-vf", scale, str(target)])
            files.append(str(target))
    else:
        rate = float(fps or 1.0)
        pattern = str(out_dir / f"frame_%04d.{ext}")
        _run([ffmpeg, "-hide_banner", "-y", "-i", input_path, "-vf", f"fps={rate:g},{scale}", pattern])
        files = sorted(str(p) for p in out_dir.glob(f"frame_*.{ext}"))

    return {"output_dir": str(out_dir), "count": len(files), "files": files}


def tool_contact_sheet(
    input_path: str,
    output_path: str,
    cols: int = 4,
    rows: int = 3,
    tile_width: int = 320,
) -> dict[str, Any]:
    ffmpeg = _require_binary("ffmpeg")
    info = tool_probe(input_path)
    dur = float(info.get("duration_sec") or 0.0)
    total_tiles = max(1, int(cols) * int(rows))
    if dur <= 0:
        raise AirVError("Cannot determine video duration for contact sheet.")
    fps = total_tiles / dur
    out = _ensure_parent(output_path)
    vf = (
        f"fps={fps:.6f},scale={int(tile_width)}:-1,"
        f"drawtext=text='%{{pts\\:hms}}':x=6:y=6:fontsize=16:fontcolor=white:box=1:boxcolor=black@0.6,"
        f"tile={int(cols)}x{int(rows)}"
    )
    _run([ffmpeg, "-hide_banner", "-y", "-i", input_path, "-frames:v", "1", "-vf", vf, str(out)])
    return {"output_path": str(out), "cols": cols, "rows": rows, "duration_sec": dur}


TOOL_DISPATCH = {
    "doctor": tool_doctor,
    "probe": tool_probe,
    "create_project": tool_create_project,
    "get_project": tool_get_project,
    "add_clip": tool_add_clip,
    "add_overlay": tool_add_overlay,
    "add_filter": tool_add_filter,
    "edit_project": tool_edit_project,
    "render_project": tool_render_project,
    "quick_cut": tool_quick_cut,
    "concat_videos": tool_concat_videos,
    "resize_aspect": tool_resize_aspect,
    "change_speed": tool_change_speed,
    "burn_subtitles": tool_burn_subtitles,
    "extract_audio": tool_extract_audio,
    "extract_frames": tool_extract_frames,
    "contact_sheet": tool_contact_sheet,
}


def dispatch_tool(name: str, arguments: dict[str, Any] | None = None, source: str = "cli") -> dict[str, Any]:
    import time
    from .activity import emit_event, summarize_args

    fn = TOOL_DISPATCH.get(name)
    if fn is None:
        raise AirVError(f"Unknown tool: {name}")
    call_id = uuid.uuid4().hex[:8]
    summary = summarize_args(arguments)
    t0 = time.monotonic()
    emit_event(event="start", tool=name, source=source, call_id=call_id, summary=summary)
    try:
        result = fn(**(arguments or {}))
    except TypeError as exc:
        err = f"Invalid arguments for '{name}': {exc}"
        emit_event(
            event="end",
            tool=name,
            source=source,
            call_id=call_id,
            ok=False,
            duration_ms=int((time.monotonic() - t0) * 1000),
            error=err,
        )
        raise AirVError(err) from exc
    except Exception as exc:
        emit_event(
            event="end",
            tool=name,
            source=source,
            call_id=call_id,
            ok=False,
            duration_ms=int((time.monotonic() - t0) * 1000),
            error=str(exc),
        )
        raise
    emit_event(
        event="end",
        tool=name,
        source=source,
        call_id=call_id,
        ok=True,
        duration_ms=int((time.monotonic() - t0) * 1000),
    )
    return result
