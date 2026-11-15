"""Офлайн-тесты ветвления action (задача 2.2) и резюме заявки (2.3).

Сеть и API не нужны: индекс и генерация подменяются.
"""

from __future__ import annotations

import engine
import llm_client
from test_engine import _patch_pipeline


class TestHandoff:
    def test_empty_retrieval_marks_handoff_but_generates(self, monkeypatch):
        """Полный промах поиска -> action=HANDOFF, но текст генерирует модель
        (мягкий отказ судья оценивает лучше фиксированной фразы, сабмит #6)."""
        _patch_pipeline(monkeypatch, assessment=(0, 0.1))
        result = engine.answer("Как приготовить борщ?", [])
        assert result.action == "HANDOFF"
        assert result.text == "Ответ из модели"  # генерация НЕ пропускается
        assert result.confidence == 0.2

    def test_contacts_beat_empty_retrieval(self, monkeypatch):
        """Клиент оставил номер — заявка важнее промаха поиска."""
        _patch_pipeline(monkeypatch, assessment=(0, 0.1),
                        reply='{"name": "", "phone": "+7 900 123-45-67", "company": "", "summary": "Просит перезвонить."}')
        result = engine.answer("Перезвоните мне: +7 900 123-45-67", [])
        assert result.action == "LEAD_FORM"
        assert result.lead is not None


class TestClarify:
    def test_weak_retrieval_marks_clarify(self, monkeypatch):
        _patch_pipeline(monkeypatch, assessment=(5, 0.40))
        result = engine.answer("А что с ценами на ветрогенераторы?", [])
        assert result.action == "CLARIFY"
        assert result.confidence == 0.45
        assert result.text == "Ответ из модели"  # текст генерируется как обычно

    def test_strong_retrieval_stays_answer(self, monkeypatch):
        _patch_pipeline(monkeypatch, assessment=(10, 0.9))
        result = engine.answer("Можно ли поставить панели на фасад?", [])
        assert result.action == "ANSWER"
        assert result.confidence == 0.8


class TestLeadForm:
    SUMMARY_JSON = ('{"name": "Иван", "phone": "+7 900 123-45-67", '
                    '"company": "ООО Ромашка", "summary": "Три склада, нужен учёт."}')

    def test_phone_triggers_lead_form(self, monkeypatch):
        chats = []

        def fake_chat(config, messages, **kw):
            chats.append(messages)
            return "Подтверждаю заявку" if len(chats) == 1 else self.SUMMARY_JSON

        _patch_pipeline(monkeypatch)
        monkeypatch.setattr(llm_client, "chat", fake_chat)
        result = engine.answer("Перезвоните: +7 900 123-45-67, меня зовут Иван", [])
        assert result.action == "LEAD_FORM"
        assert result.confidence == 0.9
        assert result.text == "Подтверждаю заявку"
        assert len(chats) == 2  # ответ + резюме
        assert result.lead["phone"] == "+7 900 123-45-67"
        assert result.lead["summary"] == "Три склада, нужен учёт."

    def test_agreement_with_company_triggers(self, monkeypatch):
        _patch_pipeline(monkeypatch)
        monkeypatch.setattr(llm_client, "chat",
                            lambda c, m, **kw: "ok" if len(m) > 1 else self.SUMMARY_JSON)
        history = [engine.Message("user", "Мы ООО Ромашка, три склада")]
        result = engine.answer("Давайте созвонимся", history)
        assert result.action == "LEAD_FORM"

    def test_explicit_lead_request_without_contacts(self, monkeypatch):
        """«Хочу оставить заявку» — форма сама соберёт контакты,
        ФИО/телефон в репликах не обязательны."""
        _patch_pipeline(monkeypatch)
        result = engine.answer("Хочу оставить заявку", [])
        assert result.action == "LEAD_FORM"

    def test_give_me_lead_form_triggers(self, monkeypatch):
        """«Дай мне форму заявки» — прямая просьба о форме."""
        _patch_pipeline(monkeypatch)
        result = engine.answer("Дай мне форму заявки", [])
        assert result.action == "LEAD_FORM"

    def test_negated_lead_request_stays_answer(self, monkeypatch):
        """Отрицание («не хочу заявку») — это отказ, а не интент."""
        _patch_pipeline(monkeypatch)
        result = engine.answer("Не хочу оставлять заявку, просто расскажите про тарифы", [])
        assert result.action == "ANSWER"
        assert result.lead is None

    def test_old_lead_in_history_does_not_retrigger(self, monkeypatch):
        """Заявка оформлена два хода назад: телефон в истории не должен
        превращать каждый следующий вопрос в LEAD_FORM (дубли заявок на сайте)."""
        _patch_pipeline(monkeypatch)
        history = [
            engine.Message("user", "Перезвоните: +7 900 123-45-67"),
            engine.Message("assistant", "Передаю заявку менеджеру."),
            engine.Message("user", "Спасибо, жду"),
            engine.Message("assistant", "Хорошего дня!"),
        ]
        result = engine.answer("А сколько стоит платформа в месяц?", history)
        assert result.action == "ANSWER"
        assert result.lead is None

    def test_contact_refusal_stays_answer(self, monkeypatch):
        """Демо-кейс №18: отказ от контактов НЕ включает LEAD_FORM."""
        _patch_pipeline(monkeypatch)
        result = engine.answer("Я пока не готов оставлять телефон. Расскажите про оценку?", [])
        assert result.action == "ANSWER"
        assert result.lead is None

    def test_broken_summary_does_not_break_answer(self, monkeypatch):
        calls = []

        def fake_chat(config, messages, **kw):
            calls.append(messages)
            if len(calls) == 2:
                raise RuntimeError("модель умерла на резюме")
            return "Подтверждаю заявку"

        _patch_pipeline(monkeypatch)
        monkeypatch.setattr(llm_client, "chat", fake_chat)
        result = engine.answer("Перезвоните: +7 900 123-45-67", [])
        assert result.action == "LEAD_FORM"
        assert result.text == "Подтверждаю заявку"
        assert result.lead is None

    def test_non_json_summary_falls_back_to_text(self, monkeypatch):
        calls = []

        def fake_chat(config, messages, **kw):
            calls.append(messages)
            return "Ответ" if len(calls) == 1 else "не json вообще"

        _patch_pipeline(monkeypatch)
        monkeypatch.setattr(llm_client, "chat", fake_chat)
        result = engine.answer("Перезвоните: +7 900 123-45-67", [])
        assert result.lead == {"summary": "не json вообще"}
