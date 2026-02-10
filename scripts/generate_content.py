from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agents.content_agent import (
    LLMConfig,
    LocalLLMClient,
    build_caption_text,
    generate_for_product,
    normalize_hashtags,
)


def read_products_csv(path: Path) -> List[Dict[str, Any]]:
    # Accept UTF-8 with BOM (common when editing on Windows).
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return [dict(r) for r in reader]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--products", required=True)
    ap.add_argument("--prompt", default="prompts/instagram_reels.txt")
    ap.add_argument("--out", default="content/generated")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--brand", default="")
    ap.add_argument("--lang", default="pt-BR")
    ap.add_argument("--provider", default=None)
    ap.add_argument("--base-url", default=None)
    ap.add_argument("--model", default=None)
    args = ap.parse_args()

    products_path = Path(args.products)
    prompt_path = Path(args.prompt)
    out_dir = Path(args.out)

    products = read_products_csv(products_path)
    if args.limit and args.limit > 0:
        products = products[: args.limit]

    prompt_template = prompt_path.read_text(encoding="utf-8")

    cfg = LLMConfig(
        provider=args.provider or ("ollama"),
        base_url=args.base_url or ("http://127.0.0.1:11434"),
        model=args.model or ("llama3.1"),
        timeout_s=int(os.getenv("LLM_TIMEOUT_S", "180")),
    )
    client = LocalLLMClient(cfg)

    brand_name = args.brand or ("".join([]) or "")

    out_dir.mkdir(parents=True, exist_ok=True)

    for p in products:
        pid = (p.get("id") or "").strip() or "unknown"
        item_dir = out_dir / pid
        item_dir.mkdir(parents=True, exist_ok=True)

        payload = generate_for_product(
            client=client,
            prompt_template=prompt_template,
            product=p,
            brand_name=brand_name or "(nao informado)",
            output_lang=args.lang,
        )

        (item_dir / "caption.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        (item_dir / "hashtags.txt").write_text(
            " ".join(normalize_hashtags(payload.get("hashtags"))) + "\n",
            encoding="utf-8",
        )

        (item_dir / "caption.txt").write_text(
            build_caption_text(payload),
            encoding="utf-8",
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
