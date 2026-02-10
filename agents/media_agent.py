from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional


class MediaError(RuntimeError):
    pass


def _which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)


def _probe_duration_seconds(path: Path) -> Optional[float]:
    ffprobe = _which("ffprobe")
    if not ffprobe:
        return None
    try:
        p = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if p.returncode != 0:
            return None
        s = (p.stdout or "").strip()
        return float(s) if s else None
    except Exception:
        return None

def _detect_font_file() -> Optional[str]:
    # Allow override.
    env_font = os.getenv("FONT_FILE")
    if env_font and Path(env_font).exists():
        return env_font

    candidates = [
        # Ubuntu/Debian
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        # macOS
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return p
    return None


def _escape_drawtext_text(s: str) -> str:
    # Escape for ffmpeg drawtext (text='...') context.
    # - Backslash first
    # - Single quote because we wrap with single quotes
    # - Colon because drawtext uses ':' as key/value separator
    # - Percent can trigger expansion in some contexts
    s = s.replace("\\", "\\\\")
    s = s.replace("'", "\\\\'")
    s = s.replace(":", "\\:")
    s = s.replace("%", "\\%")
    s = s.replace("\n", "\\n")
    return s


def _escape_drawtext_value(s: str) -> str:
    # Escape for ffmpeg drawtext values (textfile, fontfile, etc.).
    s = s.replace("\\", "\\\\")
    s = s.replace("'", "\\\\'")
    s = s.replace(":", "\\:")
    s = s.replace("%", "\\%")
    return s


@dataclass
class VideoTemplate:
    duration_seconds: int = 9
    fps: int = 30
    width: int = 1080
    height: int = 1920
    bg_blur: bool = True
    motion: Dict[str, Any] | None = None
    text: Dict[str, Any] | None = None

    @staticmethod
    def load(path: Path) -> "VideoTemplate":
        # Accept UTF-8 with BOM (common when editing on Windows).
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        motion = data.get("motion")
        if motion is True:
            motion = {"enabled": True, "type": "kenburns"}
        elif motion is False or motion is None:
            motion = {"enabled": False}
        elif isinstance(motion, dict):
            motion = {"enabled": bool(motion.get("enabled", True)), **motion}
        else:
            motion = {"enabled": True, "type": "kenburns"}
        return VideoTemplate(
            duration_seconds=int(data.get("duration_seconds", 9)),
            fps=int(data.get("fps", 30)),
            width=int(data.get("width", 1080)),
            height=int(data.get("height", 1920)),
            bg_blur=bool(data.get("bg_blur", True)),
            motion=motion,
            text=data.get("text", {}) or {},
        )


def _is_image(path: Path) -> bool:
    return path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}


def build_ffmpeg_command(
    *,
    input_path: Path,
    output_path: Path,
    overlay_text: str,
    tpl: VideoTemplate,
    bg_audio_path: Optional[Path] = None,
    voice_audio_path: Optional[Path] = None,
    textfile_path: Optional[Path] = None,
) -> list[str]:
    ffmpeg = _which("ffmpeg")
    if not ffmpeg:
        raise MediaError("ffmpeg nao encontrado no PATH")

    duration = float(tpl.duration_seconds)
    w, h = tpl.width, tpl.height
    fps = tpl.fps

    args: list[str] = [ffmpeg, "-y"]

    is_image = _is_image(input_path)
    if is_image:
        args += ["-loop", "1", "-t", str(duration), "-i", str(input_path)]
    else:
        args += ["-stream_loop", "-1", "-i", str(input_path)]

    has_bg = bool(bg_audio_path and bg_audio_path.exists())
    has_voice = bool(voice_audio_path and voice_audio_path.exists())

    # If voiceover is longer than the template, extend the video to avoid truncation.
    if has_voice and voice_audio_path:
        voice_dur = _probe_duration_seconds(voice_audio_path)
        if voice_dur and voice_dur > duration:
            # Small pad to avoid rounding truncation.
            duration = math.ceil(voice_dur * 10.0) / 10.0

    # Background audio can be looped to cover the full duration.
    if has_bg:
        args += ["-stream_loop", "-1", "-i", str(bg_audio_path)]
    if has_voice:
        args += ["-i", str(voice_audio_path)]

    font_file = _detect_font_file()
    font_clause = f":fontfile='{_escape_drawtext_value(font_file)}'" if font_file else ""

    # Compose overlay text (max 3 lines).
    text_raw = (overlay_text or "").strip()
    text = _escape_drawtext_text(text_raw) if text_raw else ""

    text_cfg = tpl.text or {}
    font_size = int(text_cfg.get("font_size", 64))
    font_color = str(text_cfg.get("font_color", "white"))
    box = 1 if bool(text_cfg.get("box", True)) else 0
    box_color = str(text_cfg.get("box_color", "black@0.45"))
    box_border_w = int(text_cfg.get("box_border_w", 24))
    x = str(text_cfg.get("x", "(w-text_w)/2"))
    y = str(text_cfg.get("y", "h*0.12"))

    motion_cfg = tpl.motion or {"enabled": False}
    motion_enabled = bool(motion_cfg.get("enabled", False))

    if is_image and motion_enabled:
        # Subtle Ken Burns motion for still images.
        # zoompan generates exactly WxH output frames.
        z_step = float(motion_cfg.get("zoom_step", 0.0008))
        z_max = float(motion_cfg.get("zoom_max", 1.08))
        vf_parts = [
            f"zoompan=z='min(zoom+{z_step},{z_max})'"
            f":x='iw/2-(iw/zoom/2)'"
            f":y='ih/2-(ih/zoom/2)'"
            f":d={int(round(duration * fps))}:s={w}x{h}",
        ]
    else:
        vf_parts = [
            f"scale={w}:{h}:force_original_aspect_ratio=increase",
            f"crop={w}:{h}",
        ]

    if tpl.bg_blur:
        filter_complex = (
            f"[0:v]{','.join(vf_parts)},split=2[vfg][vbg];"
            f"[vbg]gblur=sigma=30,eq=contrast=1.05:saturation=1.1[vbg2];"
            f"[vbg2][vfg]overlay=(W-w)/2:(H-h)/2[vbase]"
        )
        draw_in = "[vbase]"
    else:
        filter_complex = f"[0:v]{','.join(vf_parts)}[vbase]"
        draw_in = "[vbase]"

    if text_raw:
        if textfile_path:
            tf = _escape_drawtext_value(str(textfile_path))
            drawtext = (
                f"drawtext=textfile='{tf}':reload=0{font_clause}"
                f":fontsize={font_size}:fontcolor={font_color}"
                f":box={box}:boxcolor={box_color}:boxborderw={box_border_w}"
                f":x={x}:y={y}"
            )
        else:
            drawtext = (
                f"drawtext=text='{text}'{font_clause}"
                f":fontsize={font_size}:fontcolor={font_color}"
                f":box={box}:boxcolor={box_color}:boxborderw={box_border_w}"
                f":x={x}:y={y}"
            )
        filter_complex += f";{draw_in}{drawtext}[vout]"
        vmap = "[vout]"
    else:
        filter_complex += f";{draw_in}null[vout]"
        vmap = "[vout]"

    # Audio graph (optional). If no bg file is provided but voiceover exists,
    # generate a subtle synthetic ambience to avoid dead-silent videos.
    want_synth_ambience = bool(os.getenv("SYNTH_AMBIENCE", "")) or (has_voice and not has_bg)

    audio_filters = []
    aout = None

    # Input indices:
    # 0: video/image
    # 1: bg audio (if has_bg)
    # 1 or 2: voiceover depending on has_bg
    if has_bg and has_voice:
        bg_idx = 1
        voice_idx = 2
    elif has_bg and not has_voice:
        bg_idx = 1
        voice_idx = None
    elif has_voice and not has_bg:
        bg_idx = None
        voice_idx = 1
    else:
        bg_idx = None
        voice_idx = None

    if has_bg:
        bg_vol = float(os.getenv("AUDIO_VOLUME_BG", os.getenv("AUDIO_VOLUME", "0.18")))
        fade_out_start = max(0.0, float(duration) - 0.8)
        audio_filters.append(
            f"[{bg_idx}:a]aresample=44100,volume={bg_vol},"
            f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_start}:d=0.8,"
            f"aformat=sample_fmts=fltp:channel_layouts=mono[abg]"
        )
    elif want_synth_ambience:
        # Pink-ish noise, filtered to resemble room tone.
        amb_vol = float(os.getenv("AUDIO_VOLUME_AMB", "0.08"))
        audio_filters.append(
            f"anoisesrc=color=pink:amplitude=0.03:d={duration}:r=44100,"
            f"highpass=f=80,lowpass=f=8000,volume={amb_vol},"
            f"aformat=sample_fmts=fltp:channel_layouts=mono[abg]"
        )

    if has_voice:
        voice_vol = float(os.getenv("AUDIO_VOLUME_VOICE", "1.0"))
        audio_filters.append(
            f"[{voice_idx}:a]aresample=44100,volume={voice_vol},"
            f"afade=t=in:st=0:d=0.15,afade=t=out:st={max(0.0, float(duration)-0.25)}:d=0.25,"
            f"aformat=sample_fmts=fltp:channel_layouts=mono[avoice]"
        )

    af_joined = ";".join(audio_filters)
    if ("[abg]" in af_joined) and ("[avoice]" in af_joined):
        # Default: simple deterministic mix (more compatible across ffmpeg builds).
        # Optional ducking via env var if desired.
        if bool(os.getenv("AUDIO_DUCKING", "")):
            audio_filters.append(
                "[abg][avoice]sidechaincompress=threshold=0.02:ratio=10:attack=20:release=250[abgduck]"
            )
            audio_filters.append("[abgduck][avoice]amix=inputs=2:normalize=0[aout]")
        else:
            audio_filters.append("[abg][avoice]amix=inputs=2:normalize=0[aout]")
        aout = "[aout]"
    elif "[avoice]" in af_joined:
        audio_filters.append("[avoice]alimiter=limit=0.95[aout]")
        aout = "[aout]"
    elif "[abg]" in af_joined:
        audio_filters.append("[abg]alimiter=limit=0.95[aout]")
        aout = "[aout]"

    if aout:
        filter_complex = filter_complex + ";" + ";".join(audio_filters)

    args += ["-filter_complex", filter_complex, "-map", vmap]

    if aout:
        args += ["-map", aout, "-c:a", "aac", "-b:a", "128k", "-shortest"]
    else:
        args += ["-an"]

    args += [
        "-t",
        str(duration),
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output_path),
    ]

    return args


def render_video(
    *,
    input_path: Path,
    output_path: Path,
    overlay_lines: list[str],
    template_path: Path,
    bg_audio_path: Optional[Path] = None,
    voice_audio_path: Optional[Path] = None,
) -> None:
    tpl = VideoTemplate.load(template_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    overlay_lines = [l.strip() for l in overlay_lines if l and l.strip()]
    overlay_lines = overlay_lines[:3]
    text_raw = "\n".join(overlay_lines).strip()

    textfile_path: Optional[Path] = None
    if text_raw:
        textfile_path = output_path.with_suffix(".overlay.txt")
        try:
            textfile_path.write_text(text_raw + "\n", encoding="utf-8")
        except Exception:
            textfile_path = None

    cmd = build_ffmpeg_command(
        input_path=input_path,
        output_path=output_path,
        overlay_text=text_raw,
        tpl=tpl,
        bg_audio_path=bg_audio_path,
        voice_audio_path=voice_audio_path,
        textfile_path=textfile_path,
    )

    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise MediaError(
            "FFmpeg falhou.\n"
            f"CMD: {' '.join(cmd)}\n"
            f"STDERR: {p.stderr[-2000:]}"
        )
