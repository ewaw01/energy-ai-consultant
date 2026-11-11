"""FastAPI-обёртка над ядром (engine.py из корня репозитория).

Владелец — Соня (задача 3.1); Dockerfile и compose — Вадим (задача 3.4).

Контракт с Java-бэкендом — docs/design/contracts.md §3:
  POST /answer
  запрос:  {"question": str, "history": [{"role": "user"|"assistant", "content": str}]}
  ответ:   {"text": str, "action": str, "sources": [str], "confidence": float,
            "latency_ms": int, "lead": {...} | null}

Контекст сборки Docker — КОРЕНЬ репозитория: сервис импортирует engine.py,
retrieval.py, prompts.py, llm_client.py, _stub.py оттуда (PYTHONPATH).
"""

from __future__ import annotations

import sys
from pathlib import Path

# Корень репозитория — в sys.path (локальный запуск из ml-service/).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from engine import Message, answer  # noqa: E402

app = FastAPI(title="NodusTech ML-service", version="0.1.0")


class MessageIn(BaseModel):
    role: str
    content: str


class AnswerRequest(BaseModel):
    question: str
    history: list[MessageIn] = []


@app.post("/answer")
def post_answer(req: AnswerRequest) -> dict:
    result = answer(req.question, [Message(role=m.role, content=m.content) for m in req.history])
    return {
        "text": result.text,
        "action": result.action,
        "sources": result.sources,
        "confidence": result.confidence,
        "latency_ms": result.latency_ms,
        "lead": result.lead,
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
