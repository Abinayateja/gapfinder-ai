"""LLM + embedding wrapper.

* With GEMINI_API_KEY set  -> Gemini generates text/JSON and Gemini embeds chunks.
* Without a key            -> `available` is False. Callers use deterministic fallbacks, and a local
                              hashed bag-of-words embedder keeps retrieval working offline.
"""
import hashlib
import json
import logging
import math
import os
import re
import time
from collections import Counter
from pathlib import Path

log = logging.getLogger("llm")


def _load_env():
    env = Path(__file__).resolve().parent.parent / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")

STOP = set("""a an the of and or to in on for with by is are was were be been being as at from that this these those it
its which who whom what when where why how can could should would may might will shall do does did not no nor so than
then there their they them his her he she we you your our i if into over under between about also such other more most
some any each both either neither one two three given using use used per via""".split())


def _stem(w: str) -> str:
    for suf in ("ing", "edly", "ed", "es", "s", "ly"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def text_tokens(text: str):
    toks = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1]
    return [_stem(t) for t in toks]


def hash_embed(text: str, dim: int = 1024):
    """Deterministic offline embedding: hashed unigrams + bigrams, sublinear tf, L2-normalised."""
    toks = text_tokens(text)
    feats = Counter(toks)
    for a, b in zip(toks, toks[1:]):
        feats[a + "_" + b] += 0.5
    vec = [0.0] * dim
    for f, c in feats.items():
        h = int(hashlib.md5(f.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0 + math.log(c) if c >= 1 else c
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class LLM:
    def __init__(self):
        self.key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self.client = None
        if self.key:
            try:
                from google import genai

                self.client = genai.Client(api_key=self.key)
            except Exception as exc:  # pragma: no cover
                log.warning("Could not start Gemini client: %s", exc)

    @property
    def available(self) -> bool:
        return self.client is not None

    @property
    def embedder(self) -> str:
        return "gemini" if self.available else "hash"

    def text(self, prompt: str, system: str = None, temperature: float = 0.2):
        if not self.available:
            return None
        try:
            from google.genai import types

            r = self.client.models.generate_content(
                model=GEMINI_MODEL, contents=prompt,
                config=types.GenerateContentConfig(system_instruction=system, temperature=temperature))
            return (r.text or "").strip() or None
        except Exception as exc:
            log.warning("Gemini text call failed: %s", exc)
            return None

    def json(self, prompt: str, system: str = None, temperature: float = 0.2):
        if not self.available:
            return None
        try:
            from google.genai import types

            r = self.client.models.generate_content(
                model=GEMINI_MODEL, contents=prompt,
                config=types.GenerateContentConfig(system_instruction=system, temperature=temperature,
                                                   response_mime_type="application/json"))
            raw = (r.text or "").strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
            return json.loads(raw)
        except Exception as exc:
            log.warning("Gemini JSON call failed: %s", exc)
            return None

    def embed(self, texts):
        if not texts:
            return []
        if not self.available:
            return [hash_embed(t) for t in texts]
        out = []
        for i in range(0, len(texts), 64):
            batch = texts[i:i + 64]
            for attempt in range(3):
                try:
                    r = self.client.models.embed_content(model=EMBED_MODEL, contents=batch)
                    out.extend([list(e.values) for e in r.embeddings])
                    break
                except Exception as exc:
                    if attempt == 2:
                        raise RuntimeError(f"Embedding request failed: {exc}")
                    time.sleep(1.5 * (attempt + 1))
        return out


llm = LLM()
