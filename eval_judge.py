"""Имитация методики LLM-судьи платформы (регламент §8).

Для каждого вопроса два раунда (защита от порядка предъявления):
раунд 1 — A=наш, B=baseline; раунд 2 — A=baseline, B=наш.
Шкала относительно baseline: 1.0 / 0.75 / 0.5 / 0.25 / 0.0.
Score = 0.7 * MatchRate + 0.3 * WinRate.
"""
import csv
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import llm_client

OUR_CSV, BASE_CSV, GOLD_CSV, OUT_CSV = sys.argv[1:5]

JUDGE = """Ты — строгий судья ответов ИИ-консультанта МТС Energytool.
Дан эталонный ответ (golden) и два ответа: A и B.
Оцени ответ A ОТНОСИТЕЛЬНО ответа B, ориентируясь на близость к эталону:
полнота и точность фактов (главное), закрытие потребности клиента,
уточняющий вопрос где уместно, простой язык консультанта.

Ответь СТРОГО одной строкой, ровно одним из вариантов:
A значительно лучше
A немного лучше
сопоставимы
A немного хуже
A значительно хуже"""

POINTS = {
    "a значительно лучше": 1.0, "a немного лучше": 0.75, "сопоставимы": 0.5,
    "a немного хуже": 0.25, "a значительно хуже": 0.0,
}


def load(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return {str(r["id"]).strip(): (r.get("answer") or r.get("question") or "")
                for r in csv.DictReader(f)}


def judge_round(config, question, golden, a, b):
    user = f"ВОПРОС:\n{question}\n\nGOLDEN:\n{golden}\n\nОТВЕТ A:\n{a}\n\nОТВЕТ B:\n{b}"
    raw = llm_client.chat(config, [{"role": "system", "content": JUDGE},
                                   {"role": "user", "content": user}], max_tokens=64)
    line = raw.strip().lower().split("\n")[0]
    for key, val in POINTS.items():
        if key in line:
            return val, line
    return 0.5, "не распознано: " + line


def main():
    config = llm_client.load_config()
    ours, base, gold = load(OUR_CSV), load(BASE_CSV), load(GOLD_CSV)
    questions = load(sys.argv[5])
    rows, avgs = [], []
    for qid in sorted(ours, key=lambda x: int(x) if x.isdigit() else x):
        r1, _ = judge_round(config, questions[qid], gold[qid], ours[qid], base[qid])
        r2_base, _ = judge_round(config, questions[qid], gold[qid], base[qid], ours[qid])
        r2 = 1.0 - r2_base
        avg = (r1 + r2) / 2
        avgs.append(avg)
        rows.append({"id": qid, "round1": r1, "round2": r2, "avg": avg})
        print(f"Q{qid}: {r1:.2f} / {r2:.2f} -> {avg:.3f}", flush=True)

    n = len(avgs)
    match_rate = sum(avgs) / n
    wins = sum(1 for a in avgs if a > 0.5)
    losses = sum(1 for a in avgs if a < 0.5)
    win_rate = wins / (wins + losses) if (wins + losses) else 0.5
    score = 0.7 * match_rate + 0.3 * win_rate
    print(f"\nMatchRate={match_rate:.3f} WinRate={win_rate:.3f} "
          f"(W{wins}/L{losses}/T{n - wins - losses}) Score={score * 100:.1f}")
    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "round1", "round2", "avg"])
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
