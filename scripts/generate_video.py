from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agents.media_agent import render_video
from agents.tts_agent import CoquiConfig, PiperConfig, synthesize_coqui_wav, synthesize_piper_wav, TTSError


def read_products_csv(path: Path) -> List[Dict[str, Any]]:
    # Accept UTF-8 with BOM (common when editing on Windows).
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def resolve_asset(product: Dict[str, Any], assets_root: Path) -> Optional[Path]:
    # Prefer explicit asset_path in CSV.
    ap = (product.get("asset_path") or "").strip()
    if ap:
        p = Path(ap)
        if not p.is_absolute():
            p = (Path.cwd() / p).resolve()
        if p.exists():
            return p

    pid = (product.get("id") or "").strip()
    if pid:
        for ext in [".mp4", ".mov", ".m4v", ".jpg", ".jpeg", ".png", ".webp"]:
            cand = assets_root / f"{pid}{ext}"
            if cand.exists():
                return cand

    return None


def sanitize_text(text: str) -> str:
    s = unicodedata.normalize("NFKC", text or "")
    out_chars = []
    for ch in s:
        if ch in ("\n", "\t"):
            out_chars.append(ch)
            continue
        if unicodedata.category(ch).startswith("C"):
            continue
        out_chars.append(ch)
    return "".join(out_chars)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--products", required=True)
    ap.add_argument("--assets", default="content/raw")
    ap.add_argument("--generated", default="content/generated")
    ap.add_argument("--template", default="scripts/templates/basic_reel.json")
    ap.add_argument("--audio", default="")  # background music/ambience (local file)
    ap.add_argument("--tts", action="store_true")
    ap.add_argument("--piper-model", default="")
    ap.add_argument("--piper-config", default="")
    ap.add_argument("--tts-from", default="hook_caption")  # hook|caption|hook_caption
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    products = read_products_csv(Path(args.products))
    if args.limit and args.limit > 0:
        products = products[: args.limit]

    assets_root = Path(args.assets)
    generated_dir = Path(args.generated)
    template_path = Path(args.template)
    bg_audio_path = Path(args.audio).expanduser() if args.audio else None
    if bg_audio_path and not bg_audio_path.is_absolute():
        bg_audio_path = (Path.cwd() / bg_audio_path).resolve()
    if bg_audio_path and not bg_audio_path.exists():
        bg_audio_path = None

    tts_enabled = bool(args.tts) or bool(os.getenv("TTS_ENABLED", ""))
    tts_required = bool(os.getenv("TTS_REQUIRED", ""))
    tts_verbose = bool(os.getenv("TTS_VERBOSE", ""))
    tts_provider = os.getenv("TTS_PROVIDER", "piper").strip().lower()
    piper_model = args.piper_model or os.getenv("PIPER_MODEL", "")
    piper_config = args.piper_config or os.getenv("PIPER_CONFIG", "")
    coqui_model_name = os.getenv("COQUI_MODEL_NAME", "").strip()
    coqui_speaker = os.getenv("COQUI_SPEAKER", "").strip() or None
    coqui_language = os.getenv("COQUI_LANGUAGE", "").strip() or None
    coqui_speed = os.getenv("COQUI_SPEED", "").strip()

    piper_model_path = Path(piper_model).expanduser() if piper_model else None
    if piper_model_path and not piper_model_path.is_absolute():
        piper_model_path = (Path.cwd() / piper_model_path).resolve()
    piper_config_path = Path(piper_config).expanduser() if piper_config else None
    if piper_config_path and not piper_config_path.is_absolute():
        piper_config_path = (Path.cwd() / piper_config_path).resolve()

    if tts_enabled:
        if tts_provider == "piper":
            if not piper_model_path:
                msg = "TTS_ENABLED ativo, mas PIPER_MODEL nao foi definido."
                if tts_required:
                    raise SystemExit(msg)
                print(f"WARN: {msg}")
            elif not piper_model_path.exists():
                msg = f"TTS_ENABLED ativo, mas PIPER_MODEL nao existe: {piper_model_path}"
                if tts_required:
                    raise SystemExit(msg)
                print(f"WARN: {msg}")
        elif tts_provider == "coqui":
            if not coqui_model_name:
                msg = "TTS_ENABLED ativo, mas COQUI_MODEL_NAME nao foi definido."
                if tts_required:
                    raise SystemExit(msg)
                print(f"WARN: {msg}")
        else:
            msg = f"TTS_PROVIDER invalido: {tts_provider}"
            if tts_required:
                raise SystemExit(msg)
            print(f"WARN: {msg}")

    for p in products:
        pid = (p.get("id") or "").strip() or "unknown"
        item_dir = generated_dir / pid
        item_dir.mkdir(parents=True, exist_ok=True)

        asset = resolve_asset(p, assets_root)
        if not asset:
            # Skip silently; item can still be scheduled as image-only/manual.
            continue

        caption_json = item_dir / "caption.json"
        overlay_lines: list[str] = []
        if caption_json.exists():
            # Accept UTF-8 with BOM (common when editing on Windows).
            payload = json.loads(caption_json.read_text(encoding="utf-8-sig"))
            ost = payload.get("on_screen_text")
            if isinstance(ost, list):
                overlay_lines = [str(x) for x in ost]
        if not overlay_lines:
            overlay_lines = [str(p.get("name") or pid), "Veja os detalhes"]

        out_video = item_dir / "video.mp4"
        voice_wav = item_dir / "voiceover.wav"
        voice_txt = item_dir / "voiceover.txt"
        voice_err = item_dir / "voiceover_error.txt"

        voice_path = None
        has_caption = caption_json.exists()
        can_tts = False
        if tts_enabled and has_caption:
            if tts_provider == "coqui":
                can_tts = bool(coqui_model_name)
            else:
                can_tts = bool(piper_model_path)

        if can_tts:
            payload = json.loads(caption_json.read_text(encoding="utf-8-sig"))
            hook = sanitize_text(str(payload.get("hook") or "")).strip()
            caption = sanitize_text(str(payload.get("caption") or "")).strip()
            cta = sanitize_text(str(payload.get("cta") or "")).strip()

            if args.tts_from == "caption":
                text = caption
            elif args.tts_from == "hook_caption":
                # Include CTA to avoid missing the final line in TTS.
                text = " ".join([hook, caption, cta]).replace("  ", " ").strip()
            else:
                text = hook or caption

            text = (text or "").strip()
            if text:
                try:
                    voice_txt.write_text(text + "\n", encoding="utf-8")
                    if tts_provider == "coqui":
                        cfg = CoquiConfig(
                            model_name=coqui_model_name,
                            speaker=coqui_speaker,
                            language=coqui_language,
                            speed=float(coqui_speed) if coqui_speed else None,
                        )
                        synthesize_coqui_wav(text=text, out_wav=voice_wav, cfg=cfg)
                    else:
                        cfg = PiperConfig(
                            model_path=piper_model_path,
                            config_path=piper_config_path if (piper_config_path and piper_config_path.exists()) else None,
                            length_scale=float(os.getenv("PIPER_LENGTH_SCALE", "1.0")),
                            sentence_silence=float(os.getenv("PIPER_SENTENCE_SILENCE", "0.2")),
                        )
                        synthesize_piper_wav(text=text, out_wav=voice_wav, cfg=cfg)
                    voice_path = voice_wav
                    if tts_verbose:
                        print(f"INFO: voiceover generated for {pid}: {voice_wav}")
                except TTSError as e:
                    # Keep video generation working even if TTS fails, but warn loudly.
                    msg = f"TTS failed for {pid}: {e}"
                    print(f"WARN: {msg}")
                    voice_err.write_text(msg + "\n", encoding="utf-8")
                    if tts_required:
                        raise
                    voice_path = None
            else:
                if tts_verbose:
                    print(f"INFO: TTS skipped for {pid}: empty text")
        elif tts_enabled and not has_caption:
            if tts_verbose:
                print(f"INFO: TTS skipped for {pid}: missing caption.json")
        elif tts_enabled and tts_provider == "coqui" and not coqui_model_name:
            if tts_verbose:
                print(f"INFO: TTS skipped for {pid}: missing COQUI_MODEL_NAME")
        elif tts_enabled and tts_provider != "coqui" and not piper_model_path:
            if tts_verbose:
                print(f"INFO: TTS skipped for {pid}: missing PIPER_MODEL")

        render_video(
            input_path=asset,
            output_path=out_video,
            overlay_lines=overlay_lines,
            template_path=template_path,
            bg_audio_path=bg_audio_path,
            voice_audio_path=voice_path,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
