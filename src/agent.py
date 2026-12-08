"""Agent: turn a natural-language question into an answer grounded in computed facts."""
from __future__ import annotations

from .llm_client import build_messages, complete
from .metrics import compute_all, scalar_metrics


def _extract_text(body) -> str:
    if isinstance(body, dict):
        choices = body.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            content = message.get("content")
            if isinstance(content, str):
                return content.strip()
            if isinstance(content, list):
                parts = [
                    p.get("text", "")
                    for p in content
                    if isinstance(p, dict) and p.get("text")
                ]
                return "".join(parts).strip()
        error = body.get("error")
        if isinstance(error, dict) and error.get("message"):
            return str(error["message"]).strip()
    if isinstance(body, str):
        return body.strip()
    return ""


def _is_unanswerable(text: str) -> bool:
    return text.strip().upper().startswith("UNANSWERABLE")


def _sources(detailed: dict) -> list[str]:
    found: set[str] = set()
    for key, value in detailed.items():
        if isinstance(value, dict) and isinstance(value.get("sources"), list):
            found.update(value["sources"])
    return sorted(found)


def answer_question(question: str, trace_id: str | None = None) -> dict:
    question = (question or "").strip()

    if question.lower() == "ping":
        row = complete(
            [{"role": "user", "content": "Reply with the single word: pong"}],
            trace_id=trace_id,
            question_id="ping",
        )
        return {
            "answer": "pong",
            "status": "ok",
            "trace_id": row["trace_id"],
            "sources": [],
        }

    scalars = scalar_metrics()
    detailed = compute_all()
    as_of = detailed.get("as_of", "2026-10-31")
    facts = {
        "as_of": as_of,
        "metrics": scalars,
        "breakdowns": {
            key: value for key, value in detailed.items() if key != "as_of"
        },
    }

    messages = build_messages(question, facts, as_of=as_of)
    row = complete(messages, trace_id=trace_id)
    text = _extract_text(row.get("response_body"))

    if _is_unanswerable(text):
        return {
            "answer": "UNANSWERABLE",
            "status": "unanswerable",
            "trace_id": row["trace_id"],
            "sources": [],
        }

    if not text:
        return {
            "answer": None,
            "status": "ok",
            "trace_id": row["trace_id"],
            "sources": [],
            "error": row.get("error"),
        }

    return {
        "answer": text,
        "status": "ok",
        "trace_id": row["trace_id"],
        "sources": _sources(detailed),
    }
