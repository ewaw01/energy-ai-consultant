"""Единая точка обращения к моделям платформы: генерация, эмбеддинги, реранкер.

Владелец — Соня (задача 1.4; docs/tasks/sonya.md).

Правила (Технический регламент §6):
- адрес, ключ и имя модели — ТОЛЬКО из переменных окружения, никакого хардкода;
- генерация:  POST {LLM_BASE_URL}/chat/completions, заголовок Authorization: Bearer {LLM_API_KEY};
- эмбеддинги: POST /embeddings (модель BAAI/bge-m3);
- реранкер:   POST /rerank (модель Qwen3 Reranker 8B, необязателен);
- на 429 / 5xx / тайм-аут — ограниченное число повторов с паузой (§9);
- значения ключей не сохранять в коде, файлах и логах.

Локальная разработка (D-12): любой OpenAI-совместимый endpoint, например
Cloud.ru Evolution Foundation Models — пример в .env.example.
"""

from __future__ import annotations

import json
import math
import os
import time
from collections.abc import Iterator
from dataclasses import dataclass

import httpx

DEFAULT_TIMEOUT = 90.0
MAX_RETRIES = 3
RETRY_PAUSE = 0.5


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, "").strip()
    return default if not value or value == name else value


def _number(name: str, default, lower, upper, kind=int):
    try:
        return max(lower, min(upper, kind(_env(name))))
    except ValueError:
        return default


def _flag(name: str, default: bool = False) -> bool:
    value = _env(name)
    if not value:
        return default
    return value.lower() in ("1", "true", "yes", "on")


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
    # Отключать ли reasoning-режим у Qwen. Шлём ДВА параметра сразу:
    # reasoning_effort="none" (стандартный OpenAI, понимает Cloud.ru) и
    # chat_template_kwargs.enable_thinking=false (vLLM на платформе).
    # По умолчанию ВКЛЮЧЕНО (D-16 после разведки: 274,9 с на платформе);
    # явно выключить — DISABLE_THINKING=0. Если прокси не принимает параметры,
    # chat() последовательно повторяет запрос без них.
    disable_thinking: bool = False

    @property
    def ready(self) -> bool:
        """Достаточно ли данных для обращения к API (адрес и ключ)."""
        return bool(self.base_url and self.api_key)


def load_config() -> ModelConfig:
    """Читает переменные окружения платформы (LLM_* с альтернативами OPENAI_*/GEN_*)."""
    base_url = (_env("LLM_BASE_URL") or _env("BASE_URL") or _env("OPENAI_BASE_URL")).rstrip("/")
    api_key = _env("LLM_API_KEY") or _env("OPENAI_API_KEY")
    return ModelConfig(
        base_url=base_url,
        api_key=api_key,
        llm_model=_env("LLM_MODEL") or _env("GEN_MODEL") or _env("OPENAI_MODEL", "qwen/qwen3.8-27b"),
        emb_model=_env("EMB_MODEL", "baai/bge-m3"),
        reranker_model=_env("RERANKER_MODEL", "qwen/qwen3-reranker-8b"),
        temperature=_number("TEMPERATURE", 0.0, 0.0, 2.0, float),
        max_tokens=_number("MAX_TOKENS", 2048, 128, 8192),
        max_workers=_number("MAX_WORKERS", 6, 1, 8),
        top_k=_number("TOP_K", 8, 1, 30),
        reranker_top_n=_number("RERANKER_TOP_N", 8, 1, 30),
        disable_thinking=_flag("DISABLE_THINKING", default=True),
    )


def _post(client: httpx.Client, config: ModelConfig, endpoint: str, body: dict) -> dict:
    """POST с повторами на 429/5xx/сетевых ошибках (регламент §9)."""
    if not config.ready:
        raise RuntimeError("LLM_BASE_URL/LLM_API_KEY не заданы (см. .env.example)")
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            response = client.post(
                config.base_url + endpoint,
                headers={"Authorization": "Bearer " + config.api_key},
                json=body,
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            # 4xx (кроме 429) — повторять бессмысленно
            if exc.response.status_code < 500 and exc.response.status_code != 429:
                raise RuntimeError(f"LLM API {endpoint}: HTTP {exc.response.status_code}") from exc
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
        if attempt < MAX_RETRIES - 1:
            time.sleep(RETRY_PAUSE * (attempt + 1))
    raise RuntimeError(f"LLM API {endpoint}: не отвечает после {MAX_RETRIES} попыток") from last_exc


def chat(config: ModelConfig, messages: list[dict], *, max_tokens: int | None = None) -> str:
    """Один вызов генерации. `messages` — список {"role": ..., "content": ...}.

    Возвращает текст ответа. При ошибках сети/5xx/429 — повторы с паузой,
    при окончательной неудаче бросает RuntimeError (engine превратит в fallback).
    """
    payload = {
        "model": config.llm_model,
        "temperature": config.temperature,
        "max_tokens": max_tokens or config.max_tokens,
        "messages": messages,
    }
    if config.disable_thinking:
        # Qwen с Reasoning: без отключения модель тратит сотни скрытых
        # токенов на «рассуждения» — медленнее и дороже (D-15), на сложных
        # вопросах уходит за тайм-аут. Cloud.ru игнорирует chat_template_kwargs
        # (принимает 200, но reasoning_tokens остаются — замер Вадима, 16.11),
        # зато понимает стандартный reasoning_effort="none"; vLLM-платформа,
        # наоборот, понимает chat_template_kwargs. Шлём оба.
        payload["reasoning_effort"] = "none"
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    with httpx.Client(timeout=DEFAULT_TIMEOUT) as client:
        try:
            result = _post(client, config, "/chat/completions", payload)
        except RuntimeError:
            if "reasoning_effort" not in payload:
                raise
            # Прокси мог не принять reasoning_effort (4xx) — повторяем без него,
            # chat_template_kwargs остаётся (для vLLM этого достаточно).
            payload.pop("reasoning_effort")
            try:
                result = _post(client, config, "/chat/completions", payload)
            except RuntimeError:
                if "chat_template_kwargs" not in payload:
                    raise
                # Прокси не принял и chat_template_kwargs — работаем как v1 (D-16).
                payload.pop("chat_template_kwargs")
                result = _post(client, config, "/chat/completions", payload)
    answer = result["choices"][0]["message"].get("content", "")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("LLM вернула пустой ответ")
    return answer


def chat_stream(config: ModelConfig, messages: list[dict], *,
                max_tokens: int | None = None) -> Iterator[str]:
    """Потоковая генерация (SSE-режим /chat/completions, "stream": true).

    Отдаёт текстовые дельты по мере поступления. Используется только
    сайтом (ml-service -> backend -> браузер): пользователь видит ответ
    сразу, а не после полной генерации. Сабмит (solution.py) стриминг
    не использует — там важен только итоговый текст.

    Ошибки бросает RuntimeError — engine.answer_stream превратит их
    в ERROR-событие, ядро по-прежнему «не падает никогда».
    """
    payload = {
        "model": config.llm_model,
        "temperature": config.temperature,
        "max_tokens": max_tokens or config.max_tokens,
        "messages": messages,
        "stream": True,
    }
    if config.disable_thinking:
        payload["reasoning_effort"] = "none"
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    if not config.ready:
        raise RuntimeError("LLM_BASE_URL/LLM_API_KEY не заданы (см. .env.example)")

    def _open(client: httpx.Client, body: dict) -> httpx.Response:
        request = client.build_request(
            "POST",
            config.base_url + "/chat/completions",
            headers={"Authorization": "Bearer " + config.api_key},
            json=body,
        )
        response = client.send(request, stream=True)
        if response.status_code >= 400:
            response.read()
            raise RuntimeError(f"LLM API /chat/completions: HTTP {response.status_code}")
        return response

    with httpx.Client(timeout=DEFAULT_TIMEOUT) as client:
        try:
            response = _open(client, payload)
        except (RuntimeError, httpx.TransportError):
            # RuntimeError — прокси отверг параметр (4xx); TransportError —
            # Cloud.ru иногда рвёт соединение на reasoning_effort (замер 16.11).
            if "reasoning_effort" not in payload:
                raise
            payload.pop("reasoning_effort")
            try:
                response = _open(client, payload)
            except (RuntimeError, httpx.TransportError):
                if "chat_template_kwargs" not in payload:
                    raise
                payload.pop("chat_template_kwargs")
                response = _open(client, payload)

        produced = False
        try:
            for line in response.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[len("data:"):].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                for choice in chunk.get("choices", []):
                    delta = (choice.get("delta") or {}).get("content")
                    if delta:
                        produced = True
                        yield delta
        finally:
            response.close()
        if not produced:
            raise RuntimeError("LLM вернула пустой поток")


def embed(config: ModelConfig, texts: list[str]) -> list[list[float]]:
    """Эмбеддинги текстов (BAAI/bge-m3). Вектора нормализуются."""
    if not texts:
        return []
    with httpx.Client(timeout=DEFAULT_TIMEOUT) as client:
        result = _post(client, config, "/embeddings", {"model": config.emb_model, "input": texts})
    vectors: list[list[float] | None] = [None] * len(texts)
    for i, item in enumerate(result["data"]):
        pos = int(item.get("index", i))
        raw = [float(x) for x in item["embedding"]]
        norm = math.sqrt(sum(x * x for x in raw)) or 1.0
        vectors[pos] = [x / norm for x in raw]
    if any(v is None for v in vectors):
        raise RuntimeError("Эмбеддер вернул не все векторы")
    return vectors  # type: ignore[return-value]


def rerank(config: ModelConfig, query: str, documents: list[str], top_n: int) -> list[int]:
    """Реранжирование: возвращает индексы `documents` в порядке релевантности.

    Необязательный этап: при ошибке реранкера вызывающий код продолжает без него.
    """
    if not documents:
        return []
    body = {
        "model": config.reranker_model,
        "query": query,
        "documents": documents,
        "top_n": min(top_n, len(documents)),
    }
    with httpx.Client(timeout=DEFAULT_TIMEOUT) as client:
        result = _post(client, config, "/rerank", body)
    entries = result.get("results", result.get("data", []))
    return [int(item["index"]) for item in entries]
