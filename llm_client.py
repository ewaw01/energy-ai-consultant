"""Единая точка обращения к моделям платформы: генерация, эмбеддинги, реранкер.

Владелец — Соня (задача 1.4; docs/tasks/sonya.md).

Правила (Технический регламент §6):
- адрес, ключ и имя модели — ТОЛЬКО из переменных окружения, никакого хардкода;
- генерация:  POST {LLM_BASE_URL}/chat/completions, заголовок Authorization: Bearer {LLM_API_KEY};
- эмбеддинги: POST /embeddings (модель BAAI/bge-m3);
- реранкер:   POST /rerank (модель Qwen3 Reranker 8B, необязателен);
- на 429 / 5xx / тайм-аут — ограниченное число повторов с паузой (§9);
- значения ключей не сохранять в коде, файлах и логах.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from _stub import not_ready


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, "").strip()
    return default if not value or value == name else value


@dataclass(frozen=True)
class ModelConfig:
    """Конфигурация доступа к прокси платформы. Собирается только из окружения."""

    base_url: str
    api_key: str
    llm_model: str
    emb_model: str
    reranker_model: str
    temperature: float
    max_tokens: int
    max_workers: int
    top_k: int
    reranker_top_n: int


def load_config() -> ModelConfig:
    """Читает переменные окружения платформы (LLM_* с альтернативами OPENAI_*/GEN_*)."""
    not_ready("llm_client.load_config", "Соня", "1.4")


def chat(config: ModelConfig, messages: list[dict], *, max_tokens: int | None = None) -> str:
    """Один вызов генерации. `messages` — список {"role": ..., "content": ...}.

    Возвращает текст ответа. При ошибках сети/5xx/429 — повторы с паузой,
    при окончательной неудаче бросает RuntimeError (engine превратит в fallback).
    """
    not_ready("llm_client.chat", "Соня", "1.4")


def embed(config: ModelConfig, texts: list[str]) -> list[list[float]]:
    """Эмбеддинги текстов (BAAI/bge-m3). Вектора нормализуются."""
    not_ready("llm_client.embed", "Соня", "1.4")


def rerank(config: ModelConfig, query: str, documents: list[str], top_n: int) -> list[int]:
    """Реранжирование: возвращает индексы `documents` в порядке релевантности.

    Необязательный этап: при ошибке реранкера вызывающий код продолжает без него.
    """
    not_ready("llm_client.rerank", "Соня", "1.4")
