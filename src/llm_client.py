"""OpenAI-compatible LLM client (Gemini) with per-call logging.

Every call appends one JSON line to `llm_calls.jsonl` with `trace_id`,
`latency_ms`, `tokens`, and `cost` so `Starter/sum_traces.py` can aggregate it.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_LOG = "llm_calls.jsonl"
DEFAULT_AS_OF = "2026-10-31"

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def log_path() -> Path:
    return Path(os.environ.get("LLM_LOG_PATH", DEFAULT_LOG))


def base_url() -> str:
    return os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def api_key() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


def default_model() -> str:
    return os.environ.get("LLM_MODEL", DEFAULT_MODEL)


def _read_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def build_messages(
    question: str,
    facts: dict,
    *,
    as_of: str = DEFAULT_AS_OF,
) -> list[dict]:
    system = _read_prompt("system_prompt.txt")
    user = _read_prompt("user_prompt_template.txt").format(
        as_of=as_of,
        facts=json.dumps(facts, indent=2, ensure_ascii=False),
        question=question,
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def complete(
    messages: list[dict],
    *,
    trace_id: str | None = None,
    question_id: str | None = None,
    model: str | None = None,
) -> dict:
    trace_id = trace_id or str(uuid.uuid4())
    payload = {
        "model": model or default_model(),
        "messages": messages,
        "temperature": 0,
    }
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    key = api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"

    url = base_url() + "/chat/completions"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    started = time.perf_counter()
    status = None
    raw = ""
    error = None
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace") if e.fp else ""
        status = e.code
        error = f"HTTPError:{status}"
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
    latency_ms = (time.perf_counter() - started) * 1000

    try:
        parsed = json.loads(raw) if raw else None
    except Exception:
        parsed = None
    usage = (parsed or {}).get("usage") or {}
    tokens = usage.get("total_tokens") or (
        (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0)
    )
    cost = usage.get("cost") or usage.get("cost_usd")

    row = {
        "request_id": str(uuid.uuid4()),
        "trace_id": trace_id,
        "question_id": question_id,
        "latency_ms": round(latency_ms, 3),
        "tokens": tokens,
        "cost": cost,
        "http_status": status,
        "error": error,
        "response_body": parsed if parsed is not None else raw,
    }
    with log_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")
    return row
