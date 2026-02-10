from __future__ import annotations

import json
import os
import re
import sys
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests

from agents.content_schema import LLMOutput

class LLMError(RuntimeError):
    pass


def _safe_json(resp_text: str) -> Dict[str, Any]:
    try:
        data = json.loads(resp_text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _strip_json(text: str) -> str:
    # Robustly extract the first JSON object from imperfect model output.
    text = text.strip()
    if text.startswith("{") and text.endswith("}"):
        return text
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return text[start : end + 1]
    return text


def _render_prompt(prompt_template: str, product: Dict[str, Any], brand_name: str, output_lang: str) -> str:
    product_json = json.dumps(product, ensure_ascii=False, indent=None)
    out = prompt_template
    out = out.replace("{{PRODUCT_JSON}}", product_json)
    out = out.replace("{{BRAND_NAME}}", brand_name)
    out = out.replace("{{OUTPUT_LANG}}", output_lang)
    return out


@dataclass
class LLMConfig:
    provider: str
    base_url: str
    model: str
    timeout_s: int = 120
    api_key: Optional[str] = None


class LocalLLMClient:
    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    def _headers(self) -> Dict[str, str]:
        # LM Studio can optionally require authentication.
        # If no auth is enabled, this header is ignored.
        if self.cfg.api_key:
            return {"Authorization": f"Bearer {self.cfg.api_key}"}
        return {}

    def generate_json(self, prompt: str) -> Dict[str, Any]:
        provider = self.cfg.provider.lower().strip()
        if provider == "ollama":
            return self._ollama_generate_json(prompt)
        if provider in {"lmstudio", "lm-studio", "openai"}:
            return self._lmstudio_generate_json(prompt)
        raise LLMError(f"LLM_PROVIDER invalido: {self.cfg.provider}")

    def _ollama_generate_json(self, prompt: str) -> Dict[str, Any]:
        url = self.cfg.base_url.rstrip("/") + "/api/generate"
        payload = {
            "model": self.cfg.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": float(os.getenv("LLM_TEMPERATURE", "0.7")),
            },
        }
        r = requests.post(url, json=payload, timeout=self.cfg.timeout_s)
        if r.status_code >= 300:
            err = _safe_json(r.text).get("error") or r.text
            err_s = str(err)

            # Improve UX for the most common issue: model not pulled.
            if r.status_code == 404 and "model" in err_s and "not found" in err_s:
                available = []
                try:
                    tags_url = self.cfg.base_url.rstrip("/") + "/api/tags"
                    tr = requests.get(tags_url, timeout=min(10, self.cfg.timeout_s))
                    if tr.status_code < 300:
                        tdata = tr.json()
                        models = tdata.get("models") if isinstance(tdata, dict) else None
                        if isinstance(models, list):
                            for m in models:
                                if isinstance(m, dict) and isinstance(m.get("name"), str):
                                    available.append(m["name"])
                except Exception:
                    pass

                hint = (
                    f"Modelo Ollama nao encontrado: {self.cfg.model}. "
                    f"Baixe com: ollama pull {self.cfg.model}"
                )
                if available:
                    hint += f". Modelos disponiveis localmente: {', '.join(available[:20])}"
                    hint += ". Ou ajuste LLM_MODEL para um desses."
                raise LLMError(hint)

            raise LLMError(f"Ollama HTTP {r.status_code}: {err_s[:400]}")
        data = r.json()
        raw = data.get("response", "")
        return json.loads(_strip_json(raw))

    def _lmstudio_generate_json(self, prompt: str) -> Dict[str, Any]:
        # LM Studio can expose an OpenAI-compatible endpoint.
        url = self.cfg.base_url.rstrip("/") + "/v1/chat/completions"
        system_prompt = os.getenv("LLM_SYSTEM_PROMPT", "Responda somente com JSON valido.").strip()
        disable_system = bool(os.getenv("LLM_DISABLE_SYSTEM", ""))
        messages = []
        if system_prompt and not disable_system:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": float(os.getenv("LLM_TEMPERATURE", "0.7")),
        }
        r = requests.post(url, json=payload, headers=self._headers(), timeout=self.cfg.timeout_s)
        if r.status_code >= 300:
            raise LLMError(f"LM Studio HTTP {r.status_code}: {r.text[:400]}")
        data = r.json()
        raw = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        return json.loads(_strip_json(raw))


def normalize_hashtags(tags: Any) -> list[str]:
    if tags is None:
        return []
    if isinstance(tags, str):
        parts = re.split(r"\s+", tags.strip())
        tags = [p for p in parts if p]
    if not isinstance(tags, list):
        return []
    out: list[str] = []
    for t in tags:
        if not isinstance(t, str):
            continue
        t = t.strip()
        if not t:
            continue
        if not t.startswith("#"):
            t = "#" + t
        out.append(t)
    # de-dupe, preserve order
    seen = set()
    final: list[str] = []
    for t in out:
        k = t.lower()
        if k in seen:
            continue
        seen.add(k)
        final.append(t)
    return final


def sanitize_text(text: str) -> str:
    # Normalize unicode and drop control chars that can break TTS or ffmpeg.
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


def build_caption_text(payload: Dict[str, Any]) -> str:
    hook = sanitize_text(payload.get("hook") or "").strip()
    caption = sanitize_text(payload.get("caption") or "").strip()
    cta = sanitize_text(payload.get("cta") or "").strip()
    tags = normalize_hashtags(payload.get("hashtags"))

    parts = []
    if hook:
        parts.append(hook)
    if caption:
        parts.append(caption)
    if cta:
        parts.append(cta)
    if tags:
        parts.append(" ".join(tags))
    return "\n\n".join(parts).strip() + "\n"


def generate_for_product(
    *,
    client: LocalLLMClient,
    prompt_template: str,
    product: Dict[str, Any],
    brand_name: str,
    output_lang: str,
) -> Dict[str, Any]:
    prompt = _render_prompt(prompt_template, product, brand_name, output_lang)
    max_retries = int(os.getenv("LLM_MAX_RETRIES", "2"))
    max_retries = max(0, min(max_retries, 6))
    backoff_s = float(os.getenv("LLM_RETRY_BACKOFF_S", "1.5"))
    backoff_s = max(0.2, backoff_s)

    last_err: Optional[Exception] = None
    attempts = max_retries + 1

    for attempt in range(1, attempts + 1):
        try:
            raw = client.generate_json(prompt)
            model = LLMOutput.model_validate(raw)
            payload = model.model_dump()
            payload["hook"] = sanitize_text(payload.get("hook") or "")
            payload["caption"] = sanitize_text(payload.get("caption") or "")
            payload["cta"] = sanitize_text(payload.get("cta") or "")
            payload["hashtags"] = normalize_hashtags(payload.get("hashtags"))
            payload["on_screen_text"] = [sanitize_text(str(x)) for x in payload.get("on_screen_text") or []]
            payload["video_script"] = [sanitize_text(str(x)) for x in payload.get("video_script") or []]
            payload["_meta"] = {
                "provider": client.cfg.provider,
                "model": client.cfg.model,
            }
            return payload
        except Exception as e:
            last_err = e
            if attempt <= max_retries:
                wait_s = backoff_s * (2 ** (attempt - 1))
                print(f"WARN: LLM output invalid (tentativa {attempt}/{attempts}). Retrying in {wait_s:.1f}s", file=sys.stderr)
                time.sleep(wait_s)
                continue
            break

    raise LLMError(f"LLM output invalid after {attempts} attempts: {last_err}")
