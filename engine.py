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

import time
from dataclasses import dataclass, field

from _stub import NotReady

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


def _pipeline(question: str, history: list[Message]) -> Answer:
    """Конвейер: retrieval -> промпт -> генерация -> контроль -> Answer.

    Шаги (пока заглушки владельцев):
    1. retrieval.Index.search — фрагменты базы (задача 1.2);
    2. решение: отвечать / уточнить / отказать (уверенность, задача 2.2);
    3. prompts.build_answer_prompt + llm_client.chat — черновик ответа (1.6);
    4. контроль фактов: только факты из фрагментов (2.2);
    5. если клиент оставил контакты — prompts.build_lead_summary_prompt (2.3).
    """
    raise NotReady("engine._pipeline: не реализовано — Соня, задача 1.5 (docs/plan.md)")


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
