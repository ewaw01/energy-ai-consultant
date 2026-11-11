"""Точка входа сабмита: платформа запускает этот файл в Docker-контейнере.

Владелец — Соня (задача 4.2; docs/tasks/sonya.md).

Контракт платформы (Технический регламент §2–§5):
- вход:  DATA_DIR/questions.csv (UTF-8, колонки id,question);
         DATA_DIR/knowledge-base.zip (markdown). В ZIP-сабмит их НЕ кладём;
- выход: submission.csv в рабочем каталоге, ровно две колонки id,answer;
         для каждого ID — один непустой ответ, ID без повторов,
         ответ до 10 000 символов, стандартное CSV-экранирование;
- вопрос может содержать историю диалога ("Пользователь: ... / Ассистент: ...")
  — отвечаем на последнюю реплику с учётом истории (парсинг — задача 2.4);
- состояние между ID не переносится;
- лимиты: 20 минут на запуск, 8 CPU / 16 ГБ, до 128 МБ ZIP.

Каркас уже рабочий: читает вопросы, прогоняет engine.answer() и пишет
submission.csv. На заглушках engine вернёт fallback с action=STUB — сабмит
соберётся и пройдёт форматную проверку (но наберёт мало баллов, это ожидаемо).
"""

from __future__ import annotations

import csv
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from engine import FALLBACK_REPLY, answer

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
MAX_ANSWER_LEN = 10_000


def find_file(*names: str) -> Path:
    """Ищет файл в DATA_DIR и рядом (альтернативные имена — как в примере)."""
    for root in (DATA_DIR, Path.cwd()):
        for name in names:
            path = root / name
            if path.is_file():
                return path
    raise FileNotFoundError(f"Не найдены файлы: {names}")


def read_questions(path: Path) -> list[tuple[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [(str(row["id"]).strip(), str(row["question"])) for row in csv.DictReader(f)]


def parse_history(question: str) -> tuple[str, list]:
    """Делит поле question на историю диалога и последнюю реплику.

    Владелец — Соня (задача 2.4). Диалоговые кейсы выглядят как
    "Пользователь: ...\nАссистент: ...\nПользователь: <последняя реплика>".
    Возвращает (последняя_реплика, [Message, ...]).
    Пока возвращает вопрос как есть с пустой историей.
    """
    return question, []


def work(question_id: str, question: str) -> tuple[str, str]:
    try:
        last, history = parse_history(question)
        result = answer(last, history)
        text = " ".join((result.text or "").split())[:MAX_ANSWER_LEN]
        return question_id, text or FALLBACK_REPLY
    except Exception as exc:  # noqa: BLE001 — формат сабмита важнее ошибки
        print(f"Вопрос {question_id}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return question_id, FALLBACK_REPLY


def main() -> None:
    questions_path = find_file("questions.csv", "train.csv")
    questions = read_questions(questions_path)
    print(f"Вопросов: {len(questions)}", flush=True)

    answers: dict[str, str] = {}
    max_workers = int(os.getenv("MAX_WORKERS", "3") or "3")
    with ThreadPoolExecutor(max_workers=max(1, min(8, max_workers))) as pool:
        futures = [pool.submit(work, qid, q) for qid, q in questions]
        for future in as_completed(futures):
            qid, text = future.result()
            answers[qid] = text

    with open("submission.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(["id", "answer"])
        writer.writerows((qid, answers[qid]) for qid, _ in questions)
    print(f"Готов submission.csv: {len(questions)} ответов", flush=True)


if __name__ == "__main__":
    main()
