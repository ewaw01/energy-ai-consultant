"""Офлайн-тесты solution.parse_history (задача 2.4).

Формат диалоговых кейсов платформы:
"Пользователь: ...\nАссистент: ...\nПользователь: <последняя реплика>".
"""

from __future__ import annotations

import solution


class TestParseHistory:
    def test_plain_question_passes_through(self):
        question = "Сколько стоит солнечная станция?"
        last, history = solution.parse_history(question)
        assert last == question
        assert history == []

    def test_dialogue_splits_into_roles(self):
        question = (
            "Пользователь: Хотим солнечную станцию.\n"
            "Ассистент: Какая цель: экономия или резерв?\n"
            "Пользователь: И то и другое, тратим вечером.\n"
            "Ассистент: Тогда важны накопители.\n"
            "Пользователь: А сетевая станция имеет смысл?"
        )
        last, history = solution.parse_history(question)
        assert last == "А сетевая станция имеет смысл?"
        assert [(m.role, m.content) for m in history] == [
            ("user", "Хотим солнечную станцию."),
            ("assistant", "Какая цель: экономия или резерв?"),
            ("user", "И то и другое, тратим вечером."),
            ("assistant", "Тогда важны накопители."),
        ]

    def test_multiline_replica_kept_together(self):
        question = (
            "Пользователь: У нас производство.\nХотим экономить.\n"
            "Ассистент: Понял. Какой регион?\n"
            "Пользователь: Пермь. Что посоветуете?"
        )
        last, history = solution.parse_history(question)
        assert last == "Пермь. Что посоветуете?"
        assert history[0].content == "У нас производство.\nХотим экономить."
        assert history[1].role == "assistant"

    def test_colon_inside_replica_not_a_marker(self):
        question = (
            "Пользователь: Счёт вырос: с 100 до 200 тысяч. Что делать?\n"
            "Ассистент: Сравните периоды: объём, цена, мощность.\n"
            "Пользователь: Сравнили: цена выросла. Почему?"
        )
        last, history = solution.parse_history(question)
        assert last == "Сравнили: цена выросла. Почему?"
        assert len(history) == 2

    def test_ends_with_assistant_falls_back_safely(self):
        """Диалог не заканчивается репликой пользователя — ничего не режем."""
        question = "Пользователь: Привет\nАссистент: Здравствуйте!"
        last, history = solution.parse_history(question)
        assert last == question
        assert history == []

    def test_single_user_replica_not_a_dialogue(self):
        question = "Пользователь: Просто вопрос без диалога?"
        last, history = solution.parse_history(question)
        assert last == question
        assert history == []

    def test_demo_questions_parse(self):
        """Все диалоговые кейсы демо-набора парсятся, одиночные — нет."""
        from pathlib import Path
        questions = solution.read_questions(
            Path("data/demo/demo_questions.csv"))
        parsed = {qid: solution.parse_history(q) for qid, q in questions}
        # 14–18 — диалоговые (маркер «Пользователь:» и реплики ассистента)
        for qid in ("14", "15", "16", "17", "18"):
            last, history = parsed[qid]
            assert history, f"вопрос {qid} должен распарситься"
            assert last.strip()
        singles = [qid for qid, (_, h) in parsed.items() if not h]
        assert len(singles) == len(questions) - 5
