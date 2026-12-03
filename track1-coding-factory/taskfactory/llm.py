"""Minimal Gemini API client (REST, standard library only).

Environment:
  GEMINI_API_KEY   required
  GEMINI_MODEL     required, e.g. a model listed by `taskfactory llm-models`
  GEMINI_FALLBACK_MODELS  optional, comma-separated; used in order while the
                   current model keeps answering 503 (overloaded)

Every call is logged to .cache/llm_logs/ with token usage, so model use is
declared and reproducible.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from taskfactory.config import CACHE_DIR, ROOT

API = "https://generativelanguage.googleapis.com/v1beta"
MAX_RETRY_WAIT = 300
OVERLOAD_SWITCH_AFTER = 3
_UNUSABLE: set[str] = set()  # models out of quota or unavailable for this process  # consecutive 503s before moving to the next model  # seconds; a longer server-requested wait means the quota is exhausted
LOG_DIR = CACHE_DIR / "llm_logs"


def _load_dotenv() -> None:
    """Read KEY=VALUE lines from track1-coding-factory/.env without overriding the shell."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


class LLMError(RuntimeError):
    pass


def _key() -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMError("Set GEMINI_API_KEY (get one from Google AI Studio).")
    return key


def model_name() -> str:
    model = os.environ.get("GEMINI_MODEL")
    if not model:
        raise LLMError("Set GEMINI_MODEL; run `taskfactory llm-models` to see options.")
    return model.removeprefix("models/")


def model_chain() -> list[str]:
    fallbacks = os.environ.get("GEMINI_FALLBACK_MODELS", "")
    chain = [model_name()] + [m.strip().removeprefix("models/") for m in fallbacks.split(",") if m.strip()]
    return list(dict.fromkeys(chain))


def _request(method: str, url: str, body: dict | None = None, timeout: int = 600) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json", "x-goog-api-key": _key()},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def list_models() -> list[str]:
    data = _request("GET", f"{API}/models?pageSize=200")
    return sorted(
        m["name"].removeprefix("models/") for m in data.get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
    )


class Conversation:
    """A multi-turn JSON conversation, so repair feedback keeps earlier context."""

    def __init__(self, system: str, schema: dict, purpose: str, temperature: float = 0.4):
        self.system = system
        self.schema = schema
        self.purpose = purpose
        self.temperature = temperature
        self.contents: list[dict] = []
        self.usage = {"prompt_tokens": 0, "output_tokens": 0, "calls": 0}
        self.chain = [m for m in model_chain() if m not in _UNUSABLE] or model_chain()
        self.model_index = 0
        self.models_used: list[str] = []

    @property
    def model(self) -> str:
        return self.chain[self.model_index]

    def ask(self, message: str, max_retries: int = 8) -> dict:
        self.contents.append({"role": "user", "parts": [{"text": message}]})
        body = {
            "systemInstruction": {"parts": [{"text": self.system}]},
            "contents": self.contents,
            "generationConfig": {
                "temperature": self.temperature,
                "responseMimeType": "application/json",
                "responseSchema": self.schema,
            },
        }
        delay = 10.0
        overloaded = 0
        attempt = 0  # retries are counted per model, so every fallback gets a full budget
        while True:
            attempt += 1
            last = attempt >= max_retries
            try:
                data = _request("POST", f"{API}/models/{self.model}:generateContent", body)
                break
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")
                overloaded = overloaded + 1 if e.code == 503 else 0
                if e.code == 404 and self.model_index + 1 < len(self.chain):
                    _UNUSABLE.add(self.model)
                    self.model_index += 1
                    print(f"  [llm] model unavailable, switching to {self.model}")
                    overloaded, delay, attempt = 0, 10.0, 0
                    continue
                if overloaded >= OVERLOAD_SWITCH_AFTER and self.model_index + 1 < len(self.chain):
                    self.model_index += 1
                    print(f"  [llm] model overloaded, switching to {self.model}")
                    overloaded, delay, attempt = 0, 10.0, 0
                    continue
                if e.code in (429, 500, 503) and not last:
                    wait = _retry_delay(detail) or delay
                    if wait > MAX_RETRY_WAIT and self.model_index + 1 < len(self.chain):
                        # free-tier quotas are per model, so the next model may still have quota
                        _UNUSABLE.add(self.model)
                        self.model_index += 1
                        print(f"  [llm] quota exhausted, switching to {self.model}")
                        overloaded, delay, attempt = 0, 10.0, 0
                        continue
                    if wait > MAX_RETRY_WAIT:
                        raise LLMError(
                            f"Gemini quota exhausted (server asks to wait {wait:.0f}s). "
                            "Re-run later; finished specs are kept and generation resumes."
                        ) from e
                    print(f"  [llm] HTTP {e.code} from {self.model}, retrying in {wait:.0f}s")
                    time.sleep(wait + random.uniform(0, 3))
                    delay = min(delay * 2, 120)
                    continue
                raise LLMError(f"Gemini HTTP {e.code} from {self.model}: {detail[:500]}") from e
            except (urllib.error.URLError, TimeoutError) as e:
                if not last:
                    time.sleep(delay)
                    continue
                raise LLMError(f"Gemini request failed: {e}") from e

        candidates = data.get("candidates") or []
        if not candidates or not candidates[0].get("content", {}).get("parts"):
            raise LLMError(f"Gemini returned no content: {json.dumps(data)[:500]}")
        text = "".join(p.get("text", "") for p in candidates[0]["content"]["parts"])
        self.contents.append({"role": "model", "parts": [{"text": text}]})

        meta = data.get("usageMetadata", {})
        self.usage["prompt_tokens"] += meta.get("promptTokenCount", 0)
        self.usage["output_tokens"] += meta.get("candidatesTokenCount", 0)
        self.usage["calls"] += 1
        if self.model not in self.models_used:
            self.models_used.append(self.model)
        self._log(message, text, meta)
        try:
            return json.loads(text)
        except ValueError as e:
            raise LLMError(f"Gemini returned invalid JSON: {text[:300]}") from e

    def _log(self, prompt: str, response: str, meta: dict) -> None:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        (LOG_DIR / f"{stamp}-{self.purpose}.json").write_text(json.dumps({
            "model": self.model, "purpose": self.purpose, "usage": meta,
            "prompt": prompt, "response": response,
        }, indent=1), encoding="utf-8")


def _retry_delay(detail: str) -> float | None:
    try:
        for d in json.loads(detail)["error"].get("details", []):
            if "retryDelay" in d:
                return float(d["retryDelay"].rstrip("s"))
    except (ValueError, KeyError, TypeError):
        pass
    return None
