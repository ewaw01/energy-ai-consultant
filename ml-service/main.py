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
import threading
from pathlib import Path

# Корень репозитория — в sys.path (локальный запуск из ml-service/).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import StreamingResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import engine  # noqa: E402
from engine import Message, answer, answer_stream  # noqa: E402

app = FastAPI(title="NodusTech ML-service", version="0.1.0")


def _warmup() -> None:
    """Строим поисковый индекс сразу при старте: иначе его построение ложится
    на ПЕРВЫЙ вопрос клиента и тот ждёт заметно дольше остальных (замечание
    Вики при прогоне: первые ответы по 13–34 с). Ошибка не роняет сервис —
    индекс построится лениво при первом запросе, как раньше."""
    try:
        engine._get_index(engine._get_config())
        print("warmup: поисковый индекс готов", file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        print(f"warmup: индекс не построен ({exc}), построится при первом запросе",
              file=sys.stderr)


@app.on_event("startup")
def on_startup() -> None:
    threading.Thread(target=_warmup, daemon=True).start()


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


@app.post("/answer/stream")
def post_answer_stream(req: AnswerRequest) -> StreamingResponse:
    """Потоковый вариант /answer для сайта: Server-Sent Events.

    Каждое событие — строка "data: {json}\\n\\n", где json — событие
    engine.answer_stream: meta -> chunk* -> done | error. Контракт с
    Java-бэкендом — docs/design/contracts.md §3.1 (stream).
    """
    import json as _json

    history = [Message(role=m.role, content=m.content) for m in req.history]

    def events():
        for event in answer_stream(req.question, history):
            yield f"data: {_json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


@app.get("/health")
def health() -> dict:
    # status всегда ok (compose-healthcheck), готовность индекса — отдельным полем.
    return {"status": "ok", "index_ready": engine._INDEX is not None}
