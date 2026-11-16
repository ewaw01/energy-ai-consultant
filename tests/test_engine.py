"""Офлайн-тесты engine.py (задача 1.5).

Запуск: python -m pytest tests/test_engine.py -q
Сеть и API не нужны: индекс и генерация подменяются.
"""

from __future__ import annotations

import pytest

import engine
import llm_client
from _stub import NotReady
from retrieval import Chunk


@pytest.fixture(autouse=True)
def reset_engine_cache(monkeypatch):
    """Каждый тест — с чистым кешем конфига и индекса."""
    monkeypatch.setattr(engine, "_CONFIG", None)
    monkeypatch.setattr(engine, "_INDEX", None)
    yield


def _ready_config() -> llm_client.ModelConfig:
    return llm_client.ModelConfig(
        base_url="http://test", api_key="key", llm_model="m", emb_model="e",
        reranker_model="r", temperature=0.0, max_tokens=512, max_workers=1,
        top_k=5, reranker_top_n=4,
    )


class _FakeIndex:
    """Индекс-подмена: отдаёт фиксированные чанки, запоминает запрос."""

    def __init__(self, chunks: list[Chunk], assessment=(10, 0.9)):
        self._chunks = chunks
        self._assessment = assessment
        self.queries: list[str] = []

    def search(self, query, config, top_k=None):
        self.queries.append(query)
        return self._chunks

    def assess(self, query, config):
        return self._assessment


FAKE_CHUNKS = [
    Chunk(doc_name="20-products/23-solar.md", text="Текст про солнечные станции."),
    Chunk(doc_name="20-products/22-askue.md", text="Текст про АСКУЭ."),
]


def _patch_pipeline(monkeypatch, chunks=FAKE_CHUNKS, reply="Ответ из модели",
                    assessment=(10, 0.9)):
    """Подменяет конфиг, индекс и генерацию. Возвращает фейковый индекс.

    Фактчек-проход выключен: иначе он сдвигает последовательность вызовов
    chat в тестах, считающих обращения (резюме заявки идёт вторым вызовом).
    Поведение фактчека покрыто отдельным тестом.
    """
    monkeypatch.setenv("VERIFY_ANSWERS", "0")
    index = _FakeIndex(chunks, assessment)
    monkeypatch.setattr(engine, "_get_config", lambda: _ready_config())
    monkeypatch.setattr(engine, "_get_index", lambda config: index)
    monkeypatch.setattr(llm_client, "chat", lambda config, messages, **kw: reply)
    return index


class TestPipelineHappyPath:
    def test_answer_with_sources(self, monkeypatch):
        _patch_pipeline(monkeypatch)
        result = engine.answer("Сколько стоит солнечная станция?", [])
        assert result.action == "ANSWER"
        assert result.text == "Ответ из модели"
        assert set(result.sources) == {"20-products/23-solar.md", "20-products/22-askue.md"}
        assert result.confidence == 0.8
        assert result.latency_ms >= 0

    def test_retrieval_gets_full_dialogue(self, monkeypatch):
        """Поиск получает весь диалог (hit@5 18/18 против 12/18 у последней реплики)."""
        index = _patch_pipeline(monkeypatch)
        history = [engine.Message("user", "хотим экономить на электричестве"),
                   engine.Message("assistant", "какая у вас площадь крыши?")]
        engine.answer("около 500 квадратов", history)
        query = index.queries[0]
        assert "хотим экономить" in query
        assert "500 квадратов" in query

    def test_history_passed_to_llm(self, monkeypatch):
        captured = {}

        def fake_chat(config, messages, **kw):
            captured["messages"] = messages
            return "ok"

        _patch_pipeline(monkeypatch)
        monkeypatch.setattr(llm_client, "chat", fake_chat)
        history = [engine.Message("user", "вопрос один"), engine.Message("assistant", "ответ один")]
        engine.answer("вопрос два", history)
        roles = [m["role"] for m in captured["messages"]]
        assert roles[0] == "system"
        assert captured["messages"][-1]["role"] == "user"
        assert captured["messages"][-1]["content"].startswith("вопрос два")
        assert {"role": "assistant", "content": "ответ один"} in captured["messages"]
        assert "Фрагменты базы знаний" in captured["messages"][0]["content"]


class TestNeverFalls:
    def test_no_kb_returns_stub(self, monkeypatch, tmp_path):
        """Нет knowledge-base.zip — STUB с причиной, а не падение."""
        monkeypatch.setattr(engine, "_get_config", lambda: _ready_config())
        monkeypatch.setenv("DATA_DIR", str(tmp_path))  # пустая папка
        monkeypatch.chdir(tmp_path)
        result = engine.answer("любой вопрос", [])
        assert result.action == "STUB"
        assert result.text == engine.FALLBACK_REPLY
        assert "knowledge-base.zip" in result.sources[0]

    def test_no_api_keys_returns_stub(self, monkeypatch):
        monkeypatch.delenv("LLM_BASE_URL", raising=False)
        monkeypatch.delenv("BASE_URL", raising=False)
        monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
        monkeypatch.delenv("LLM_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        result = engine.answer("любой вопрос", [])
        assert result.action == "STUB"
        assert result.text == engine.FALLBACK_REPLY

    def test_llm_error_returns_error(self, monkeypatch):
        _patch_pipeline(monkeypatch)

        def boom(config, messages, **kw):
            raise RuntimeError("модель не отвечает")

        monkeypatch.setattr(llm_client, "chat", boom)
        result = engine.answer("любой вопрос", [])
        assert result.action == "ERROR"
        assert result.text == engine.FALLBACK_REPLY
        assert "модель не отвечает" in result.sources[0]

    def test_answer_never_raises(self, monkeypatch):
        monkeypatch.setattr(engine, "_pipeline", lambda q, h: 1 / 0)
        result = engine.answer("любой вопрос", [])
        assert result.action == "ERROR"
        assert result.text


class TestPromptAssembly:
    def test_build_answer_prompt_structure(self):
        import prompts
        messages = prompts.build_answer_prompt(
            "вопрос", [{"role": "user", "content": "раньше спрашивал"}],
            ["[doc.md]\nтекст фрагмента"])
        assert messages[0]["role"] == "system"
        assert "[doc.md]" in messages[0]["content"]
        assert messages[-1]["role"] == "user"
        assert messages[-1]["content"].startswith("вопрос")  # + суффикс-напоминание
        assert {"role": "user", "content": "раньше спрашивал"} in messages

    def test_build_answer_prompt_lead_suffix(self):
        """При заявке суффикс приглашает заполнить форму, а не спрашивать
        регион/мощность (замечание Вики: текст и форма не стыковались)."""
        import prompts
        messages = prompts.build_answer_prompt(
            "Хочу оставить заявку", [], ["[doc.md]\nтекст"], lead_wanted=True)
        last = messages[-1]["content"]
        assert "форма" in last
        assert "регион" in last  # в инструкции «не задавай вопросов про регион…»


class TestVerifyPass:
    def test_verify_replaces_draft(self, monkeypatch):
        """Фактчек включён: второй вызов chat (проверка) заменяет черновик."""
        monkeypatch.setenv("VERIFY_ANSWERS", "1")
        calls = []

        def fake_chat(config, messages, **kw):
            calls.append(messages)
            return "Черновик с выдумкой" if len(calls) == 1 else "Проверенный ответ"

        index = _FakeIndex(FAKE_CHUNKS, (10, 0.9))
        monkeypatch.setattr(engine, "_get_config", lambda: _ready_config())
        monkeypatch.setattr(engine, "_get_index", lambda config: index)
        monkeypatch.setattr(llm_client, "chat", fake_chat)
        result = engine.answer("вопрос", [])
        assert result.text == "Проверенный ответ"
        assert len(calls) == 2
        # Фактчек получает и фрагменты, и черновик
        joined = str(calls[1])
        assert "Черновик" in joined

    def test_verify_failure_keeps_draft(self, monkeypatch):
        """Фактчек упал — остаётся черновик, ответ не ломается."""
        monkeypatch.setenv("VERIFY_ANSWERS", "1")
        calls = []

        def fake_chat(config, messages, **kw):
            calls.append(messages)
            if len(calls) == 2:
                raise RuntimeError("модель умерла на проверке")
            return "Черновик"

        index = _FakeIndex(FAKE_CHUNKS, (10, 0.9))
        monkeypatch.setattr(engine, "_get_config", lambda: _ready_config())
        monkeypatch.setattr(engine, "_get_index", lambda config: index)
        monkeypatch.setattr(llm_client, "chat", fake_chat)
        result = engine.answer("вопрос", [])
        assert result.text == "Черновик"


def _patch_stream(monkeypatch, deltas=("Ответ ", "из ", "модели"),
                  chunks=FAKE_CHUNKS, assessment=(10, 0.9)):
    """Подменяет конфиг, индекс и ПОТОКОВУЮ генерацию."""
    monkeypatch.setenv("VERIFY_ANSWERS", "0")
    index = _FakeIndex(chunks, assessment)
    monkeypatch.setattr(engine, "_get_config", lambda: _ready_config())
    monkeypatch.setattr(engine, "_get_index", lambda config: index)
    monkeypatch.setattr(llm_client, "chat_stream", lambda config, messages, **kw: iter(deltas))
    return index


class TestAnswerStream:
    """Потоковый путь answer_stream: meta -> chunk* -> done | error."""

    def test_meta_chunks_done(self, monkeypatch):
        _patch_stream(monkeypatch)
        events = list(engine.answer_stream("Сколько стоит солнечная станция?", []))
        kinds = [e["event"] for e in events]
        assert kinds[0] == "meta"
        assert kinds[-1] == "done"
        assert kinds[1:-1] == ["chunk"] * 3
        meta = events[0]
        assert meta["action"] == "ANSWER"
        assert set(meta["sources"]) == {"20-products/23-solar.md", "20-products/22-askue.md"}
        done = events[-1]
        assert done["text"] == "Ответ из модели"
        assert done["lead"] is None
        assert done["latency_ms"] >= 0

    def test_stream_matches_sync_answer(self, monkeypatch):
        """Тот же конвейер: поток и answer() отвечают одинаково."""
        _patch_stream(monkeypatch, deltas=("А", "Б", "В"))
        monkeypatch.setattr(llm_client, "chat", lambda config, messages, **kw: "АБВ")
        sync = engine.answer("вопрос", [])
        streamed = list(engine.answer_stream("вопрос", []))
        assert streamed[-1]["text"] == sync.text
        assert streamed[0]["action"] == sync.action
        assert streamed[0]["sources"] == sync.sources
        assert streamed[0]["confidence"] == sync.confidence

    def test_farewell_single_chunk(self, monkeypatch):
        """Благодарность: без вызова модели — meta, один чанк, done."""
        _patch_stream(monkeypatch)
        events = list(engine.answer_stream("Спасибо!", []))
        assert [e["event"] for e in events] == ["meta", "chunk", "done"]
        assert events[1]["text"] == engine.FAREWELL_REPLY
        assert events[-1]["text"] == engine.FAREWELL_REPLY

    def test_lead_form_done_carries_lead(self, monkeypatch):
        """Телефон в реплике: meta с LEAD_FORM, резюме — в done."""
        _patch_stream(monkeypatch)
        monkeypatch.setattr(llm_client, "chat",
                            lambda config, messages, **kw: '{"summary": "Хочет АСКУЭ"}')
        events = list(engine.answer_stream("Мой номер +7 900 123-45-67", []))
        assert events[0]["action"] == "LEAD_FORM"
        assert events[-1]["lead"] == {"summary": "Хочет АСКУЭ"}

    def test_llm_error_yields_error_event(self, monkeypatch):
        """Поток не открылся: error-событие с fallback-текстом, а не исключение."""
        _patch_stream(monkeypatch)

        def boom(config, messages, **kw):
            raise RuntimeError("модель не отвечает")

        monkeypatch.setattr(llm_client, "chat_stream", boom)
        events = list(engine.answer_stream("вопрос", []))
        assert [e["event"] for e in events] == ["meta", "error"]
        assert events[-1]["action"] == "ERROR"
        assert events[-1]["text"] == engine.FALLBACK_REPLY
        assert "модель не отвечает" in events[-1]["sources"][0]

    def test_no_keys_yields_stub_event(self, monkeypatch):
        for var in ("LLM_BASE_URL", "BASE_URL", "OPENAI_BASE_URL", "LLM_API_KEY", "OPENAI_API_KEY"):
            monkeypatch.delenv(var, raising=False)
        events = list(engine.answer_stream("вопрос", []))
        assert [e["event"] for e in events] == ["error"]
        assert events[0]["action"] == "STUB"
        assert events[0]["text"] == engine.FALLBACK_REPLY

    def test_verify_enabled_delegates_to_sync(self, monkeypatch):
        """VERIFY_ANSWERS=1: фактчек несовместим с потоком — синхронный путь
        одним чанком, фактчек-проход при этом выполняется."""
        monkeypatch.setenv("VERIFY_ANSWERS", "1")
        calls = []

        def fake_chat(config, messages, **kw):
            calls.append(messages)
            return "Черновик" if len(calls) == 1 else "Проверенный ответ"

        index = _FakeIndex(FAKE_CHUNKS, (10, 0.9))
        monkeypatch.setattr(engine, "_get_config", lambda: _ready_config())
        monkeypatch.setattr(engine, "_get_index", lambda config: index)
        monkeypatch.setattr(llm_client, "chat", fake_chat)
        events = list(engine.answer_stream("вопрос", []))
        assert [e["event"] for e in events] == ["meta", "chunk", "done"]
        assert events[-1]["text"] == "Проверенный ответ"
        assert len(calls) == 2  # черновик + фактчек
