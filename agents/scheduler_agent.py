from __future__ import annotations

import csv
import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


class ScheduleError(RuntimeError):
    pass


@dataclass
class Slot:
    iso: str

    @property
    def dt(self) -> datetime:
        # Accept ISO 8601 with offset.
        return datetime.fromisoformat(self.iso)

    @property
    def day_dir(self) -> str:
        return self.dt.strftime("%Y-%m-%d")

    @property
    def time_prefix(self) -> str:
        return self.dt.strftime("%H%M")


def load_slots(slots_json_path: Path) -> List[Slot]:
    # Accept UTF-8 with BOM (common when editing on Windows).
    data = json.loads(slots_json_path.read_text(encoding="utf-8-sig"))
    slots = data.get("slots")
    if not isinstance(slots, list) or not slots:
        raise ScheduleError("slots.json invalido: campo slots vazio")
    out = [Slot(str(s)) for s in slots]
    out.sort(key=lambda s: s.dt)
    return out


def list_generated_items(generated_dir: Path) -> List[Path]:
    # Each item is a directory containing caption.json and (optional) video.mp4.
    if not generated_dir.exists():
        return []
    items = [p for p in generated_dir.iterdir() if p.is_dir()]
    items.sort(key=lambda p: p.name)
    return items


def _safe_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def stage_queue(
    *,
    generated_dir: Path,
    ready_dir: Path,
    slots_json_path: Path,
    rotate: bool = True,
) -> Path:
    slots = load_slots(slots_json_path)
    items = list_generated_items(generated_dir)
    if not items:
        raise ScheduleError(f"Nenhum item em {generated_dir}")

    queue_csv = ready_dir / "POSTING_QUEUE.csv"
    ready_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for idx, slot in enumerate(slots):
        item = items[idx % len(items)] if rotate else items[min(idx, len(items) - 1)]
        job_id = f"{slot.day_dir}_{slot.time_prefix}_{item.name}"

        target = ready_dir / slot.day_dir / f"{slot.time_prefix}_{job_id}"
        target.mkdir(parents=True, exist_ok=True)

        # Copy artifacts.
        for name in [
            "caption.json",
            "caption.txt",
            "hashtags.txt",
            "video.mp4",
            "voiceover.wav",
            "voiceover.txt",
        ]:
            src = item / name
            if src.exists():
                _safe_copy(src, target / name)

        artifacts = {
            "caption_json": str((target / "caption.json")) if (target / "caption.json").exists() else "",
            "caption_txt": str((target / "caption.txt")) if (target / "caption.txt").exists() else "",
            "hashtags_txt": str((target / "hashtags.txt")) if (target / "hashtags.txt").exists() else "",
            "video_mp4": str((target / "video.mp4")) if (target / "video.mp4").exists() else "",
            "voiceover_wav": str((target / "voiceover.wav")) if (target / "voiceover.wav").exists() else "",
            "voiceover_txt": str((target / "voiceover.txt")) if (target / "voiceover.txt").exists() else "",
        }

        errors: list[str] = []
        for req_key in ["caption_json", "caption_txt", "hashtags_txt"]:
            if not artifacts.get(req_key):
                errors.append(f"missing_{req_key}")

        status = "error" if errors else "ok"
        manifest = {
            "job_id": job_id,
            "slot_iso": slot.iso,
            "source_item": item.name,
            "folder": str(target),
            "status": status,
            "errors": errors,
            "artifacts": artifacts,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        (target / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        rows.append(
            {
                "slot_iso": slot.iso,
                "job_id": job_id,
                "folder": str(target),
                "video": artifacts["video_mp4"],
                "caption": artifacts["caption_txt"],
                "hashtags": artifacts["hashtags_txt"],
                "voiceover_wav": artifacts["voiceover_wav"],
                "voiceover_txt": artifacts["voiceover_txt"],
                "manifest": str((target / "manifest.json")),
                "status": status,
            }
        )

    with queue_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    return queue_csv
