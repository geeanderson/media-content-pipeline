from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agents.scheduler_agent import stage_queue


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--generated", default="content/generated")
    ap.add_argument("--ready", default="content/ready_to_post")
    ap.add_argument("--slots", required=True)
    ap.add_argument("--no-rotate", action="store_true")
    args = ap.parse_args()

    queue = stage_queue(
        generated_dir=Path(args.generated),
        ready_dir=Path(args.ready),
        slots_json_path=Path(args.slots),
        rotate=not args.no_rotate,
    )
    print(str(queue))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
