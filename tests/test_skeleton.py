"""Тесты каркаса: ядро никогда не падает, формат сабмита соблюдён.

Запуск: `make test` (pytest). Тесты НЕ требуют базу знаний и доступ к модели —
работают на заглушках, как и в CI.
"""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import FALLBACK_REPLY, Message, answer  # noqa: E402


def test_answer_never_crashes_on_stubs():
    """На неготовых модулях answer() возвращает fallback, а не исключение."""
    result = answer("Подскажите, как снизить счёт за электроэнергию?")
    assert result.text
    assert result.action in {"STUB", "ERROR"}
    assert isinstance(result.latency_ms, int)


def test_answer_accepts_history():
    history = [Message(role="user", content="Хочу солнечную станцию"),
               Message(role="assistant", content="Какая цель: экономия или резерв?")]
    result = answer("И то и другое", history)
    assert result.text


def test_solution_writes_submission(tmp_path):
    """solution.py читает questions.csv и пишет корректный submission.csv."""
    (tmp_path / "questions.csv").write_text(
        "id,question\n1,Тестовый вопрос\n2,Второй вопрос\n", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "solution.py")],
        cwd=tmp_path, env={"DATA_DIR": str(tmp_path), "PATH": "/usr/bin:/bin"},
        capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    with open(tmp_path / "submission.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["id"] for r in rows] == ["1", "2"]
    assert all(r["answer"].strip() for r in rows)
    assert set(rows[0].keys()) == {"id", "answer"}


def test_demo_fixtures_present_and_valid():
    """Демо-набор организаторов на месте: 18 вопросов и 18 эталонных ответов."""
    for name in ("demo_questions.csv", "demo_output.csv"):
        path = ROOT / "data" / "demo" / name
        assert path.is_file(), f"Нет {path}"
        with open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 18
