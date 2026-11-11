"""Ядро консультанта: вопрос + история диалога -> ответ.

Владелец — Соня (задача 1.5; docs/tasks/sonya.md).
Контракты — docs/design/contracts.md (меняет только лид).

ГЛАВНОЕ ПРАВИЛО ПРОЕКТА: ядро одно. Эти функции используются и сабмитом
(solution.py), и сайтом (ml-service -> backend -> фронтенд). Отдельной
логики «для сайта» не пишем — иначе ответы разойдутся.

Обёртка «никогда не падает»: любая ошибка конвейера -> безопасный ответ
с action=ERROR и текстом-заглушкой. Платформа требует непустой ответ
на каждый ID (регламент §3), а сайт — чтобы чат не ломался.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from _stub import NotReady
import llm_client
import prompts
import retrieval

# Ответ при внутренней ошибке или неготовых модулях (не изменять без Вики).
FALLBACK_REPLY = (
    "Извините, сейчас не могу сформировать ответ. "
    "Попробуйте переформулировать вопрос или оставьте заявку — поможет специалист."
)


@dataclass(frozen=True)
class Message:
    """Одна реплика диалога. role: "user" | "assistant"."""

    role: str
    content: str


@dataclass
class Answer:
    """Результат работы консультанта (контракт §1, docs/design/contracts.md)."""

    text: str                     # текст ответа клиенту
    action: str                   # ANSWER | CLARIFY | HANDOFF | LEAD_FORM | STUB | ERROR
    sources: list[str] = field(default_factory=list)   # doc_name использованных фрагментов (режим отладки)
    confidence: float = 0.0       # 0..1, ниже порога -> CLARIFY (порог в конфиге)
    latency_ms: int = 0           # время ответа (режим отладки)
    lead: dict | None = None      # заявка менеджеру, если action == LEAD_FORM (контракт §4)


# Кеш на процесс: конфиг и поисковый индекс строим один раз — на платформе
# solution.py отвечает на все вопросы в одном запуске, на сайте ml-service
# живёт постоянно. Переиспользование критично для лимита 20 минут.
_CONFIG: llm_client.ModelConfig | None = None
_INDEX: retrieval.Index | None = None

# Сколько последних реплик истории передаём в генерацию (контроль контекста).
HISTORY_LIMIT = 10


def _get_config() -> llm_client.ModelConfig:
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = llm_client.load_config()
    return _CONFIG


def _find_kb() -> Path:
    """Ищет knowledge-base.zip: в DATA_DIR (платформа), рядом, в ./data (локально)."""
    candidates: list[Path] = []
    data_dir = os.getenv("DATA_DIR", "").strip()
    if data_dir:
        candidates.append(Path(data_dir) / "knowledge-base.zip")
    candidates += [Path("knowledge-base.zip"), Path("data") / "knowledge-base.zip"]
    for path in candidates:
        if path.is_file():
            return path
    raise NotReady("engine: knowledge-base.zip не найден (искали: "
                   + ", ".join(str(p) for p in candidates) + ")")


def _get_index(config: llm_client.ModelConfig) -> retrieval.Index:
    global _INDEX
    if _INDEX is None:
        _INDEX = retrieval.build_index_from_kb(str(_find_kb()), config)
    return _INDEX


def _retrieval_query(question: str, history: list[Message]) -> str:
    """Запрос в поиск — ВЕСЬ диалог, а не последняя реплика: замер на
    демо-вопросах дал hit@5 18/18 против 12/18 у последней реплики."""
    parts = [m.content for m in history if m.content.strip()]
    parts.append(question)
    return "\n".join(parts)


def _pipeline(question: str, history: list[Message]) -> Answer:
    """Конвейер: retrieval -> промпт -> генерация -> Answer.

    Реализовано (1.5): поиск фрагментов -> prompts.build_answer_prompt ->
    llm_client.chat -> Answer(action=ANSWER, sources=использованные документы).
    Дальше по плану: ветвление ANSWER/CLARIFY/HANDOFF по уверенности (2.2),
    сбор заявки и резюме диалога (2.3).
    """
    config = _get_config()
    if not config.ready:
        raise NotReady("engine._pipeline: LLM_BASE_URL/LLM_API_KEY не заданы "
                       "(локально — см. .env.example; на платформе подставляются сами)")

    index = _get_index(config)
    chunks = index.search(_retrieval_query(question, history), config)
    fragments = [f"[{c.doc_name}]\n{c.text}" for c in chunks]
    history_dicts = [{"role": m.role, "content": m.content} for m in history[-HISTORY_LIMIT:]]
    messages = prompts.build_answer_prompt(question, history_dicts, fragments)
    text = llm_client.chat(config, messages)

    sources = sorted({c.doc_name for c in chunks})
    # Уверенность v0 — константа-эвристика; настоящая оценка — задача 2.2.
    return Answer(text=text, action="ANSWER", sources=sources,
                  confidence=0.8 if chunks else 0.3)


def answer(question: str, history: list[Message] | None = None) -> Answer:
    """Единая точка входа ядра. Никогда не бросает исключений.

    question — последняя реплика пользователя; history — предыдущие реплики
    (для сабмита парсится из поля question, для сайта — из БД).
    """
    started = time.monotonic()
    history = history or []
    try:
        result = _pipeline(question, history)
    except NotReady as exc:
        result = Answer(text=FALLBACK_REPLY, action="STUB", sources=[str(exc)])
    except Exception as exc:  # noqa: BLE001 — ядро не падает никогда
        result = Answer(text=FALLBACK_REPLY, action="ERROR", sources=[f"{type(exc).__name__}: {exc}"])
    result.latency_ms = int((time.monotonic() - started) * 1000)
    return result
