"""Локальная оценка качества на демо-вопросах организаторов.

Владелец — Соня (задача 4.1; docs/tasks/sonya.md).

Зачем: сабмитов всего 5 в день, поэтому основной цикл «изменил ->
проверил» — локальный. Демо-набор (data/demo/demo_questions.csv,
18 вопросов) прогоняется через то же ядро, что и сабмит, а ответы
сравниваются с эталонными data/demo/demo_output.csv.

Метрика: LLM-судья (та же модель, что и ответы) оценивает каждый ответ
относительно эталона по 10-балльной шкале — ближе всего к методике
платформы (регламент §8). Судья шумит на ±1-2 балла на вопрос, решения
принимать по среднему на всём наборе и по сериям прогонов.

ВАЖНО: demo_output.csv — ориентир по смыслу, а не скрипт для заучивания.
Проверочные вопросы платформы нам неизвестны, переобучаться на демо нельзя.

Запуск: python eval.py  (нужен .env с ключами, см. .env.example).
Результаты: eval_results/eval-<timestamp>.csv (в git не попадает).
"""

from __future__ import annotations

import csv
import re
import statistics
import time
from collections import Counter
from pathlib import Path

import engine
import llm_client
import solution

JUDGE_PROMPT = """Ты — строгий судья ответов ИИ-консультанта МТС Energytool.
Оцени ОТВЕТ относительно ЭТАЛОНА по 10-балльной шкале.

Критерии (по убыванию важности):
- факты совпадают с эталоном, ничего не выдумано (главный критерий);
- закрыта потребность клиента, при необходимости задан уточняющий вопрос;
- простой живой язык консультанта, коротко, без списков и канцелярита.

Шкала: 9-10 — как эталон или лучше; 7-8 — верно, но с недочётами;
4-6 — частично неверно или мимо; 1-3 — выдумка или отказ там, где есть ответ.

Ответь СТРОГО в формате:
Балл: <число 1-10>
Причина: <одно предложение>"""


def _judge(config: llm_client.ModelConfig, question: str,
           golden: str, candidate: str) -> tuple[int, str]:
    """Оценка одного ответа судьёй. Возвращает (балл, причина)."""
    user = (f"ВОПРОС КЛИЕНТА:\n{question}\n\n"
            f"ЭТАЛОН:\n{golden}\n\nОТВЕТ:\n{candidate}")
    raw = llm_client.chat(
        config,
        [{"role": "system", "content": JUDGE_PROMPT},
         {"role": "user", "content": user}],
        max_tokens=256,
    )
    score_match = re.search(r"Балл:\s*(\d+)", raw)
    score = max(1, min(10, int(score_match.group(1)))) if score_match else 0
    reason = raw.split("Причина:")[-1].strip() if "Причина:" in raw else raw.strip()
    return score, reason


def run_eval(questions_csv: str, golden_csv: str | None = None,
             judge: bool = True, out_dir: str = "eval_results") -> dict:
    """Прогоняет вопросы через engine.answer() и считает метрики.

    Возвращает: число вопросов, средняя длина ответа, распределение action,
    средняя latency_ms; при переданном golden и judge=True — средний балл
    LLM-судьи против эталона. Детали пишутся в eval_results/*.csv.
    """
    config = engine._get_config()  # noqa: SLF001 — eval живёт рядом с ядром
    questions = solution.read_questions(Path(questions_csv))
    golden: dict[str, str] = {}
    if golden_csv:
        with open(golden_csv, encoding="utf-8-sig", newline="") as f:
            golden = {str(r["id"]).strip(): str(r["answer"]) for r in csv.DictReader(f)}

    rows: list[dict] = []
    for qid, question in questions:
        last, history = solution.parse_history(question)
        result = engine.answer(last, history)
        row = {
            "id": qid, "action": result.action, "latency_ms": result.latency_ms,
            "answer": result.text, "golden": golden.get(qid, ""),
            "score": "", "reason": "",
        }
        if judge and golden.get(qid) and config.ready:
            try:
                row["score"], row["reason"] = _judge(config, question, golden[qid], result.text)
            except Exception as exc:  # noqa: BLE001 — судья не должен ронять прогон
                row["reason"] = f"судья недоступен: {exc}"
        rows.append(row)
        print(f"[{qid}] {result.action} {result.latency_ms}мс балл={row['score']}", flush=True)

    scores = [r["score"] for r in rows if isinstance(r["score"], int) and r["score"] > 0]
    metrics = {
        "questions": len(rows),
        "avg_len": round(statistics.mean(len(r["answer"]) for r in rows)),
        "actions": dict(Counter(r["action"] for r in rows)),
        "avg_latency_ms": round(statistics.mean(r["latency_ms"] for r in rows)),
        "judge_avg": round(statistics.mean(scores), 2) if scores else None,
        "judge_min": min(scores) if scores else None,
    }

    Path(out_dir).mkdir(exist_ok=True)
    out_path = Path(out_dir) / f"eval-{time.strftime('%Y%m%d-%H%M%S')}.csv"
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)
    metrics["out"] = str(out_path)
    return metrics


if __name__ == "__main__":
    result = run_eval("data/demo/demo_questions.csv", "data/demo/demo_output.csv")
    print("\n=== Метрики ===")
    for key, value in result.items():
        print(f"{key}: {value}")
