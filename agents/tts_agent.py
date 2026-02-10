from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


class TTSError(RuntimeError):
    pass


def _which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)


@dataclass
class PiperConfig:
    model_path: Path
    config_path: Optional[Path] = None
    speaker: Optional[int] = None
    length_scale: Optional[float] = None
    noise_scale: Optional[float] = None
    noise_w: Optional[float] = None
    sentence_silence: Optional[float] = None


@dataclass
class CoquiConfig:
    model_name: str
    speaker: Optional[str] = None
    language: Optional[str] = None
    speed: Optional[float] = None


def _piper_candidates() -> list[list[str]]:
    # Prefer a native CLI if present. If installed via pip inside a venv,
    # the entrypoint should still be available, but we keep fallbacks.
    cands: list[list[str]] = []
    piper = _which("piper")
    if piper:
        cands.append([piper])
    py = _which("python") or _which("python3")
    if py:
        cands.append([py, "-m", "piper"])
    return cands


def _coqui_candidates() -> list[list[str]]:
    cands: list[list[str]] = []
    tts = _which("tts")
    if tts:
        cands.append([tts])
    py = _which("python") or _which("python3")
    if py:
        cands.append([py, "-m", "TTS"])
    return cands


def synthesize_piper_wav(*, text: str, out_wav: Path, cfg: PiperConfig) -> None:
    if not cfg.model_path.exists():
        raise TTSError(f"Modelo Piper nao encontrado: {cfg.model_path}")
    if cfg.config_path and not cfg.config_path.exists():
        raise TTSError(f"Config Piper nao encontrada: {cfg.config_path}")

    out_wav.parent.mkdir(parents=True, exist_ok=True)

    last_err = ""
    tried: list[str] = []
    for base_cmd in _piper_candidates():
        tried.append(" ".join(base_cmd))
        cmd = list(base_cmd) + ["--model", str(cfg.model_path), "--output_file", str(out_wav)]
        if cfg.config_path:
            cmd += ["--config", str(cfg.config_path)]
        if cfg.speaker is not None:
            cmd += ["--speaker", str(int(cfg.speaker))]
        if cfg.length_scale is not None:
            cmd += ["--length_scale", str(float(cfg.length_scale))]
        if cfg.noise_scale is not None:
            cmd += ["--noise_scale", str(float(cfg.noise_scale))]
        if cfg.noise_w is not None:
            cmd += ["--noise_w", str(float(cfg.noise_w))]
        if cfg.sentence_silence is not None:
            cmd += ["--sentence_silence", str(float(cfg.sentence_silence))]

        p = subprocess.run(cmd, input=text, text=True, capture_output=True)
        if p.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 0:
            return
        last_err = (p.stderr or p.stdout or "")[-2000:]

    raise TTSError(
        "Piper nao executou corretamente. Certifique-se que o binario/entrypoint existe no venv.\n"
        "Dica: ative o venv e rode `python -m pip show piper-tts` e `which piper`.\n"
        f"Tried: {', '.join(tried) or '(none)'}\n"
        f"Last error: {last_err}"
    )


def synthesize_coqui_wav(*, text: str, out_wav: Path, cfg: CoquiConfig) -> None:
    if not cfg.model_name:
        raise TTSError("COQUI_MODEL_NAME nao definido.")

    out_wav.parent.mkdir(parents=True, exist_ok=True)

    last_err = ""
    tried: list[str] = []
    for base_cmd in _coqui_candidates():
        tried.append(" ".join(base_cmd))
        cmd = list(base_cmd) + [
            "--text",
            text,
            "--model_name",
            cfg.model_name,
            "--out_path",
            str(out_wav),
        ]
        if cfg.speaker:
            cmd += ["--speaker_idx", str(cfg.speaker)]
        if cfg.language:
            cmd += ["--language_idx", str(cfg.language)]
        if cfg.speed is not None:
            cmd += ["--speed", str(float(cfg.speed))]

        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 0:
            return
        last_err = (p.stderr or p.stdout or "")[-2000:]

    raise TTSError(
        "Coqui TTS nao executou corretamente. Certifique-se que o binario/entrypoint existe no venv.\n"
        "Dica: ative o venv e rode `python -m pip show TTS` e `which tts`.\n"
        f"Tried: {', '.join(tried) or '(none)'}\n"
        f"Last error: {last_err}"
    )
