"""Прогон engine по произвольному набору вопросов -> CSV с ответами.

Использование (из корня репозитория, с подгруженным .env):
    python eval_run.py tests/eval_questions.csv out.csv

Пары «вопросы + эталоны»: data/demo/* (18 платформенных примеров) и
tests/eval_questions.csv + tests/eval_golden.csv (36 adversarial-вопросов).
Оценка результата против baseline — eval_judge.py (методика §8 регламента).
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import engine
import solution

questions_csv, out_csv = sys.argv[1], sys.argv[2]

questions = solution.read_questions(Path(questions_csv))

rows = []
for qid, q in questions:
    last, history = solution.parse_history(q)
    r = engine.answer(last, history)
    rows.append((qid, r.action, " ".join(r.text.split())))
    print(qid, r.action, flush=True)

with open(out_csv, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["id", "action", "answer"])
    w.writerows(rows)
