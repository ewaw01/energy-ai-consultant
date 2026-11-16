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

import json
import os
import re
import time
from collections.abc import Iterator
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

# Реплика-«только благодарность» — детерминированное прощание без вызова
# модели: LLM в этой ситуации продолжала презентовать продукт и тянуть
# контакты (серия v16, E24), а эталон — короткое вежливое завершение.
_GRATITUDE_ONLY = re.compile(
    r"^\s*(спасибо|спс|благодарю(\s+вас)?|большое\s+спасибо|спасибо\s+большое)"
    r"[\s!.]*$",
    re.IGNORECASE,
)
FAREWELL_REPLY = (
    "Пожалуйста, обращайтесь! Если появятся вопросы по учёту или захотите "
    "бесплатную оценку для вашего объекта — возвращайтесь, помогу разобраться."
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

# --- Ветвление action (задача 2.2) ---
# Пороги силы совпадения с базой (см. retrieval.Index.assess). Наружу можно
# вынести в env при тюнинге (задача 4.2) — пока константы, подобраны
# консервативно: HANDOFF только при полном промахе поиска.
HANDOFF_COS = 0.35   # ниже — в базе точно ничего нет -> честный отказ
CLARIFY_COS = 0.50   # нашлось, но слабо -> помечаем ответ как уточняющий

# Детектор готовности оставить заявку (LEAD_FORM). Срабатывает на контакты,
# явное согласие на связь или прямую просьбу о заявке — НЕ на любое
# упоминание слова «телефон» (демо-кейс №18: отказ от контактов не должен
# включать LEAD_FORM).
_PHONE = re.compile(r"(?:\+7|8)[\s\-(]*\d{3}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}")
_AGREEMENT = re.compile(
    r"(перезвоните|позвоните|свяжитесь|созвонимся|жду звонка|"
    r"оставляю\s+(номер|телефон|контакты)|мой\s+номер|записывайте)",
    re.IGNORECASE,
)
_NAME = re.compile(r"меня\s+зовут", re.IGNORECASE)
_COMPANY = re.compile(r"\b(ООО|ИП|АО|ПАО|ЗАО)\b")

# Прямая просьба о заявке («хочу оставить заявку», «дай форму заявки»):
# форма сама соберёт контакты, поэтому ФИО/телефон в репликах не нужны.
# Отрицание («не хочу», «пока не готов») — это отказ, а не интент (демо №18).
_LEAD_NOUN = re.compile(r"заявк", re.IGNORECASE)
_LEAD_VERB = re.compile(
    r"(оставить|оставляю|оформ\w+|подать|отправить|сделать|заполн\w+|"
    r"дайте|дай\b|покажите|покажи|нужна|нужно|хочу|давайте)",
    re.IGNORECASE,
)
_LEAD_NEGATION = re.compile(
    r"(не\s+(хочу|буду|надо|нужно|готов\w*)|пока\s+не|без\s+заявк\w*)",
    re.IGNORECASE,
)


def _lead_detected(user_messages: list[str]) -> bool:
    """Клиент дал контакты, явно согласился на связь или прямо попросил
    заявку — в НЕДАВНИХ репликах.

    Окно — две последние реплики пользователя, а не вся история: иначе после
    оформления заявки телефон оставался бы в истории сессии, и каждый следующий
    вопрос снова помечался бы LEAD_FORM (для сайта — лишние заявки-дубли).
    """
    if not user_messages:
        return False
    last = user_messages[-1]
    recent = "\n".join(user_messages[-2:])
    if _PHONE.search(last):
        return True
    if (_LEAD_NOUN.search(last) and _LEAD_VERB.search(last)
            and not _LEAD_NEGATION.search(last)):
        return True
    return bool(_AGREEMENT.search(last) and
                (_NAME.search(recent) or _COMPANY.search(recent) or _PHONE.search(recent)))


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


# Синонимы для поиска (не для ответа): клиентские слова -> термины базы.
# Серия v16: «садоводство» не находило раздел про СНТ (E36), вопрос про
# доступ к данным не находил раздел про персональные данные (E35).
_QUERY_EXPANSIONS: list[tuple[tuple[str, ...], str]] = [
    (("садовод", "дачн", "дача", "участк"), "СНТ садоводческое товарищество"),
    (("тсж", "жкх", "управляющая компания"), "ТСЖ управляющая компания многоквартирный дом абоненты"),
]


def _retrieval_query(question: str, history: list[Message]) -> str:
    """Запрос в поиск — ВЕСЬ диалог, а не последняя реплика: замер на
    демо-вопросах дал hit@5 18/18 против 12/18 у последней реплики."""
    parts = [m.content for m in history if m.content.strip()]
    parts.append(question)
    query = "\n".join(parts)
    low = query.lower().replace("ё", "е")
    for needles, expansion in _QUERY_EXPANSIONS:
        if any(n in low for n in needles):
            query += "\n" + expansion
    # «данные + доступ/хранение/безопасность» -> раздел про персональные данные
    if "данн" in low and any(w in low for w in ("доступ", "хран", "безопасн", "защит", "увед", "передач")):
        query += "\nперсональные данные абонентов защита хранение доступ"
    return query


def _build_lead(config: llm_client.ModelConfig, history_dicts: list[dict]) -> dict:
    """Резюме заявки вторым вызовом модели (задача 2.3, контракт §4).

    Просим строгий JSON; если модель вернула не-JSON — кладём сырой текст
    в summary: заявка без структуры лучше, чем без резюме. Любая ошибка
    гасится вызывающим кодом (answer() не падает никогда).
    """
    raw = llm_client.chat(config, prompts.build_lead_summary_prompt(history_dicts),
                          max_tokens=512)
    try:
        lead = json.loads(raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```"))
        if not isinstance(lead, dict):
            raise ValueError("не объект")
    except (ValueError, json.JSONDecodeError):
        lead = {"summary": raw.strip()}
    lead = {k: (str(v).strip() if v is not None else "") for k, v in lead.items()}
    lead.setdefault("summary", "")
    return lead


@dataclass
class _Prepared:
    """Всё, что конвейер знает ДО генерации: общий результат _prepare
    для синхронного (_pipeline) и потокового (answer_stream) путей."""

    config: llm_client.ModelConfig
    messages: list[dict]
    action: str
    confidence: float
    sources: list[str]
    fragments: list[str]                 # для фактчек-прохода (VERIFY_ANSWERS)
    lead_wanted: bool
    history_with_question: list[dict]    # для резюме заявки
    farewell: bool = False               # благодарность — модель не нужна


def _prepare(question: str, history: list[Message]) -> _Prepared:
    """Общая часть конвейера: retrieval + ветвление action + промпт.

    action/sources/confidence НЕ зависят от текста генерации, поэтому
    потоковый путь может отдать их клиенту первым событием — браузер
    сразу рисует отладочный блок, пока текст ещё печатается.
    """
    config = _get_config()
    if not config.ready:
        raise NotReady("engine._pipeline: LLM_BASE_URL/LLM_API_KEY не заданы "
                       "(локально — см. .env.example; на платформе подставляются сами)")

    index = _get_index(config)

    # Благодарность без вопроса -> короткое прощание, модель не нужна.
    if _GRATITUDE_ONLY.match(question) and not _lead_detected(
            [m.content for m in history if m.role == "user"]):
        return _Prepared(config=config, messages=[], action="ANSWER", confidence=0.9,
                         sources=[], fragments=[], lead_wanted=False,
                         history_with_question=[], farewell=True)

    query = _retrieval_query(question, history)
    chunks = index.search(query, config)
    bm25_positive, cosine_top = index.assess(query, config)

    user_messages = [m.content for m in history if m.role == "user"] + [question]
    history_dicts = [{"role": m.role, "content": m.content} for m in history[-HISTORY_LIMIT:]]
    sources = sorted({c.doc_name for c in chunks})

    # Полный промах поиска -> action=HANDOFF. Текст всё равно генерирует
    # модель: мягкий отказ «ближайший ответ + специалист» из промпта
    # оценивается судьёй лучше фиксированной фразы (сабмит #6, -3.1).
    out_of_scope = bm25_positive == 0 and cosine_top < HANDOFF_COS
    lead_wanted = _lead_detected(user_messages)

    fragments = [f"[{c.doc_name}]\n{c.text}" for c in chunks]
    # lead_wanted влияет на суффикс промпта: при заявке текст приглашает
    # заполнить форму под сообщением, а не спрашивает регион/мощность.
    messages = prompts.build_answer_prompt(question, history_dicts, fragments,
                                           lead_wanted=lead_wanted)

    action, confidence = "ANSWER", 0.8
    if lead_wanted:
        action, confidence = "LEAD_FORM", 0.9
    elif out_of_scope:
        action, confidence = "HANDOFF", 0.2
    elif cosine_top >= 0 and cosine_top < CLARIFY_COS:
        action, confidence = "CLARIFY", 0.45

    return _Prepared(config=config, messages=messages, action=action,
                     confidence=confidence, sources=sources, fragments=fragments,
                     lead_wanted=lead_wanted,
                     history_with_question=history_dicts + [{"role": "user", "content": question}])


def _pipeline(question: str, history: list[Message]) -> Answer:
    """Конвейер: _prepare -> генерация -> Answer.

    1.5: поиск фрагментов -> build_answer_prompt -> chat -> Answer.
    2.2: ветвление action — HANDOFF при полном промахе поиска (честный
    отказ без генерации), CLARIFY при слабом совпадении, LEAD_FORM при
    контактах/согласии на связь, иначе ANSWER.
    2.3: при LEAD_FORM — резюме диалога вторым вызовом модели (Answer.lead).
    """
    prep = _prepare(question, history)
    if prep.farewell:
        return Answer(text=FAREWELL_REPLY, action="ANSWER",
                      sources=[], confidence=0.9, lead=None)

    text = llm_client.chat(prep.config, prep.messages)

    # Фактчек-проход вторым вызовом модели (задача 4.2). Эксперимент на
    # E-наборе (5 прогонов x 36 вопросов): обе редакции проверяющего промпта
    # дали результат ХУЖЕ, чем без прохода (мимо 38% -> 45%/41%) — модель
    # портит хорошие ответы переписыванием. Выключен по умолчанию, включить
    # можно VERIFY_ANSWERS=1 (decisions.txt, 13.11).
    if os.getenv("VERIFY_ANSWERS", "0") != "0":
        try:
            checked = llm_client.chat(
                prep.config, prompts.build_verify_prompt(question, prep.fragments, text))
            if checked and checked.strip():
                text = checked
        except Exception:  # noqa: BLE001 — фактчек не должен ломать ответ
            pass

    lead: dict | None = None
    if prep.lead_wanted:
        try:
            lead = _build_lead(prep.config, prep.history_with_question)
        except Exception:
            lead = None  # заявка без резюме не блокирует ответ

    return Answer(text=text, action=prep.action, sources=prep.sources,
                  confidence=prep.confidence, lead=lead)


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


def answer_stream(question: str, history: list[Message] | None = None) -> Iterator[dict]:
    """Потоковая версия answer() для сайта (ml-service -> SSE -> браузер).

    Генератор событий:
      {"event": "meta",  "action": ..., "sources": [...], "confidence": ...}
      {"event": "chunk", "text": "..."}                    — 0..N раз
      {"event": "done",  "text": полный текст, "lead": {...}|None,
       "latency_ms": int}
      {"event": "error", "text": FALLBACK_REPLY, "action": STUB|ERROR,
       "sources": [...], "latency_ms": int}                — вместо исключения

    Как и answer(), никогда не бросает: ядро «не падает никогда».
    Сабмит (solution.py) эту функцию не использует — там синхронный путь.
    """
    started = time.monotonic()
    history = history or []

    def _elapsed() -> int:
        return int((time.monotonic() - started) * 1000)

    # Фактчек-проход несовместим с потоком: переписанный текст нельзя
    # «отозвать» из уже отправленных чанков. Если VERIFY_ANSWERS включён,
    # идём синхронным путём и отдаём ответ одним чанком.
    if os.getenv("VERIFY_ANSWERS", "0") != "0":
        result = answer(question, history)
        yield {"event": "meta", "action": result.action,
               "sources": result.sources, "confidence": result.confidence}
        yield {"event": "chunk", "text": result.text}
        yield {"event": "done", "text": result.text, "lead": result.lead,
               "latency_ms": result.latency_ms}
        return

    try:
        prep = _prepare(question, history)
        if prep.farewell:
            yield {"event": "meta", "action": "ANSWER", "sources": [], "confidence": 0.9}
            yield {"event": "chunk", "text": FAREWELL_REPLY}
            yield {"event": "done", "text": FAREWELL_REPLY, "lead": None,
                   "latency_ms": _elapsed()}
            return

        yield {"event": "meta", "action": prep.action,
               "sources": prep.sources, "confidence": prep.confidence}

        parts: list[str] = []
        for delta in llm_client.chat_stream(prep.config, prep.messages):
            parts.append(delta)
            yield {"event": "chunk", "text": delta}
        text = "".join(parts)

        lead: dict | None = None
        if prep.lead_wanted:
            try:
                lead = _build_lead(prep.config, prep.history_with_question)
            except Exception:
                lead = None  # заявка без резюме не блокирует ответ

        yield {"event": "done", "text": text, "lead": lead, "latency_ms": _elapsed()}
    except NotReady as exc:
        yield {"event": "error", "text": FALLBACK_REPLY, "action": "STUB",
               "sources": [str(exc)], "latency_ms": _elapsed()}
    except Exception as exc:  # noqa: BLE001 — ядро не падает никогда
        yield {"event": "error", "text": FALLBACK_REPLY, "action": "ERROR",
               "sources": [f"{type(exc).__name__}: {exc}"], "latency_ms": _elapsed()}
