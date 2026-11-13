"""Поиск по базе знаний (RAG-часть без генерации).

Владелец — Соня (задачи 1.1–1.3; docs/tasks/sonya.md).

Пайплайн: документы -> чанки -> гибридный поиск (BM25 + эмбеддинги)
-> необязательный реранкер -> лучшие фрагменты.

Ограничения кейса:
- факты о продуктах Energytool — только из этой базы (ограничение 2);
- в ZIP-сабмит индексы и данные НЕ включаются: база приходит на платформе
  как knowledge-base.zip в DATA_DIR (регламент §2, §4).

Устойчивость: эмбеддинги и реранкер — опциональные усилители. Если API
недоступен, поиск работает на одном BM25 (лучше слабее, чем упасть).
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import llm_client

WORD = re.compile(r"[0-9A-Za-zА-Яа-яЁё]{2,}")
HEADING = re.compile(r"^(#{1,3})\s+(.*)$")

# Лёгкий стемминг: срезаем типичные русские окончания, оставляя основу >= 4
# символов. Без этого BM25 не сводит «счётчиков» и «счётчик». Намеренно
# консервативный список — точность важнее полноты (проверено на демо-вопросах).
ENDINGS = (
    "иями", "ями", "ами", "ией", "ием", "иям", "иях", "ения", "ение", "ениях",
    "ов", "ев", "ей", "ам", "ям", "ах", "ях", "ия", "ие", "ий", "ой", "ый",
    "ая", "ое", "ые", "ого", "его", "ему", "ому", "ых", "их", "ым", "им",
    "ую", "юю", "ы", "и", "а", "я", "о", "е", "у", "ю", "ь",
)


def _stem(word: str) -> str:
    if len(word) <= 5:
        return word
    for ending in ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[: -len(ending)]
    return word

# Чанкинг: целимся в 400–1200 символов; разделы больше MAX режем по абзацам.
CHUNK_MIN = 200
CHUNK_MAX = 1200

# Слияние BM25 и векторного поиска — Reciprocal Rank Fusion.
RRF_K = 60
BM25_CANDIDATES = 20
VEC_CANDIDATES = 20

# Разнообразие выдачи: не больше MAX_CHUNKS_PER_DOC чанков из одного
# документа. Длинные многосекционные документы (23-solar.md, 22-askue.md)
# иначе забивают топ своими разделами, и модель не видит смежные продукты
# (серия v16: E31 — сроки АСКУЭ, E36 — садоводство без платформы учёта).
MAX_CHUNKS_PER_DOC = 2


def _diversify(chunks: "list[Chunk]", limit: int, per_doc: int) -> "list[Chunk]":
    """Отбирает до limit чанков, не более per_doc из одного документа.

    Порядок исходной выдачи сохраняется; если после ограничения чанков
    меньше limit (узкий запрос про один документ) — добираем отброшенными
    в исходном порядке, чтобы выдача не проседала по полноте.
    """
    picked: list[Chunk] = []
    overflow: list[Chunk] = []
    counts: dict[str, int] = {}
    for c in chunks:
        if counts.get(c.doc_name, 0) < per_doc:
            picked.append(c)
            counts[c.doc_name] = counts.get(c.doc_name, 0) + 1
        else:
            overflow.append(c)
        if len(picked) >= limit:
            break
    if len(picked) < limit:
        picked += overflow[: limit - len(picked)]
    return picked


def _words(text: str) -> list[str]:
    return [_stem(w) for w in WORD.findall(text.lower().replace("ё", "е"))]


@dataclass(frozen=True)
class Chunk:
    """Фрагмент документа базы знаний."""

    doc_name: str  # имя файла, например "20-products/23-solar.md"
    text: str      # текст фрагмента
    meta: dict = field(default_factory=dict)  # заголовок раздела, номер чанка и т.п.


def load_documents(kb_zip_path: str) -> list[tuple[str, str]]:
    """Читает knowledge-base.zip, возвращает [(имя_файла, текст)] для .md/.txt.

    Пропускает __MACOSX и служебные файлы (как в sample_submission).
    """
    documents: list[tuple[str, str]] = []
    with zipfile.ZipFile(kb_zip_path) as archive:
        for name in sorted(archive.namelist()):
            if name.startswith("__MACOSX/") or Path(name).suffix.lower() not in (".md", ".txt"):
                continue
            text = archive.read(name).decode("utf-8-sig", errors="replace")
            if text.strip():
                documents.append((name, text))
    if not documents:
        raise ValueError("База знаний не содержит файлов .md или .txt")
    return documents


def _split_long(section: str, heading: str) -> list[str]:
    """Режет слишком длинный раздел по абзацам, склеивая мелкие."""
    parts: list[str] = []
    current = ""
    for para in re.split(r"\n\s*\n", section):
        para = para.strip()
        if not para:
            continue
        candidate = (current + "\n\n" + para).strip() if current else para
        if len(candidate) <= CHUNK_MAX:
            current = candidate
        else:
            if current:
                parts.append(current)
            # Абзац сам длиннее лимита — режем жёстко по символам
            while len(para) > CHUNK_MAX:
                cut = para.rfind(" ", 0, CHUNK_MAX)
                cut = cut if cut > CHUNK_MIN else CHUNK_MAX
                parts.append(para[:cut])
                para = para[cut:].strip()
            current = para
    if current:
        parts.append(current)
    # Заголовок раздела добавляем в начало каждого куска — для контекста модели
    if heading and len(parts) > 1:
        parts = [f"{heading}\n{p}" if not p.startswith(heading) else p for p in parts]
    return parts


def chunk_document(name: str, text: str) -> list[Chunk]:
    """Режет документ на фрагменты по структуре Markdown (заголовки ## / ###),
    а не по фиксированной длине — в файлах базы осмысленные разделы.
    Слишком длинные разделы режутся по абзацам, слишком короткие склеиваются
    с соседними. В meta кладём заголовок раздела и номер чанка.
    """
    sections: list[tuple[str, str]] = []  # (заголовок, текст раздела)
    heading, buf = "", []
    for line in text.splitlines():
        m = HEADING.match(line)
        if m:
            if buf:
                sections.append((heading, "\n".join(buf).strip()))
            heading = m.group(2).strip()
            buf = [line]
        else:
            buf.append(line)
    if buf:
        sections.append((heading, "\n".join(buf).strip()))

    raw: list[tuple[str, str]] = []
    for head, body in sections:
        if not body:
            continue
        if len(body) <= CHUNK_MAX:
            raw.append((head, body))
        else:
            raw.extend((head, part) for part in _split_long(body, head))

    # Склейка мелких соседних чанков
    merged: list[tuple[str, str]] = []
    for head, body in raw:
        if merged and len(body) < CHUNK_MIN and len(merged[-1][1]) + len(body) <= CHUNK_MAX:
            prev_head, prev_body = merged[-1]
            merged[-1] = (prev_head, prev_body + "\n\n" + body)
        else:
            merged.append((head, body))

    return [Chunk(doc_name=name, text=body, meta={"heading": head, "n": i})
            for i, (head, body) in enumerate(merged)]


def _cosine_scores(query_vec: list[float], matrix: list[list[float]]) -> list[float]:
    return [sum(a * b for a, b in zip(query_vec, row)) for row in matrix]


def _rrf_merge(rankings: list[list[int]], limit: int) -> list[int]:
    """Reciprocal Rank Fusion по нескольким ранжированиям индексов."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (RRF_K + rank + 1)
    return [idx for idx, _ in sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]]


class Index:
    """Индекс по чанкам базы знаний: BM25 всегда, эмбеддинги — если доступны."""

    def __init__(self, chunks: list[Chunk], bm25, vectors: list[list[float]] | None):
        self.chunks = chunks
        self._bm25 = bm25
        self._vectors = vectors

    def search(self, query: str, config: llm_client.ModelConfig, top_k: int | None = None) -> list[Chunk]:
        """Гибридный поиск: BM25 ∪ векторный -> слияние (RRF) -> (опц.) реранкер.

        Возвращает до top_k лучших фрагментов (по умолчанию config.top_k).
        Эмбеддинги и реранкер при ошибке API пропускаются — поиск не падает.
        """
        limit = top_k or config.top_k

        # 1. BM25
        bm25_scores = self._bm25.get_scores(_words(query))
        bm25_ranking = sorted(range(len(bm25_scores)),
                              key=lambda i: bm25_scores[i], reverse=True)[:BM25_CANDIDATES]
        rankings = [bm25_ranking]

        # 2. Векторный (если эмбеддинги посчитаны при построении)
        if self._vectors is not None and config.ready:
            try:
                query_vec = llm_client.embed(config, [query])[0]
                vec_scores = _cosine_scores(query_vec, self._vectors)
                vec_ranking = sorted(range(len(vec_scores)),
                                     key=lambda i: vec_scores[i], reverse=True)[:VEC_CANDIDATES]
                rankings.append(vec_ranking)
            except Exception:
                pass  # остаёмся на BM25

        # Пул кандидатов шире top_k: из него собираем финальную выдачу
        # с ограничением на число чанков из одного документа (разнообразие).
        # Иначе многосекционные документы (солнечные станции, АСКУЭ) занимают
        # всю выдачу и вытесняют релевантные разделы других документов —
        # регрессии E31/E35/E36 в серии v16 (decisions.txt, 13.11).
        pool_size = max(limit * 3, config.reranker_top_n, 24)
        merged = _rrf_merge(rankings, limit=pool_size)
        pool = [self.chunks[i] for i in merged]
        candidates = _diversify(pool, limit=max(limit, config.reranker_top_n),
                                per_doc=MAX_CHUNKS_PER_DOC)

        # 3. Реранкер (необязательный этап, регламент §7)
        if config.ready and config.reranker_top_n > 0 and len(candidates) > 1:
            try:
                order = llm_client.rerank(config, query, [c.text for c in candidates],
                                          config.reranker_top_n)
                picked = [candidates[i] for i in order if 0 <= i < len(candidates)]
                if picked:
                    # Реранкер может вернуть меньше limit фрагментов — добираем
                    # остатком RRF-выдачи, чтобы в промпт уходило до top_k.
                    seen = {id(c) for c in picked}
                    picked += [c for c in candidates if id(c) not in seen]
                    return picked[:limit]
            except Exception:
                pass  # остаёмся на RRF

        return candidates[:limit]

    def assess(self, query: str, config: llm_client.ModelConfig) -> tuple[int, float]:
        """Сила совпадения запроса с базой (задача 2.2, ветвление action).

        Возвращает (bm25_positive, cosine_top):
        - bm25_positive — сколько чанков набрали BM25-скор > 0; 0 означает,
          что лексически запрос с базой не пересекается вообще;
        - cosine_top — максимальный косинус по эмбеддингам, -1.0, если
          вектора недоступны (тогда судим только по BM25).
        """
        scores = self._bm25.get_scores(_words(query))
        bm25_positive = sum(1 for s in scores if s > 0)
        cosine_top = -1.0
        if self._vectors is not None and config.ready:
            try:
                query_vec = llm_client.embed(config, [query])[0]
                cosine_top = max(_cosine_scores(query_vec, self._vectors))
            except Exception:
                cosine_top = -1.0
        return bm25_positive, cosine_top


def build_index(chunks: list[Chunk], config: llm_client.ModelConfig) -> Index:
    """Строит поисковый индекс: BM25 + векторный (эмбеддинги bge-m3).

    Эмбеддинги считаются одним проходом при построении; при ошибке API
    индекс остаётся BM25-only.
    """
    from rank_bm25 import BM25Okapi

    bm25 = BM25Okapi([_words(c.text) for c in chunks])
    vectors: list[list[float]] | None = None
    if config.ready:
        try:
            vectors = llm_client.embed(config, [c.text for c in chunks])
        except Exception:
            vectors = None
    return Index(chunks, bm25, vectors)


def build_index_from_kb(kb_zip_path: str, config: llm_client.ModelConfig) -> Index:
    """Полный цикл: knowledge-base.zip -> документы -> чанки -> индекс."""
    documents = load_documents(kb_zip_path)
    chunks = [chunk for name, text in documents for chunk in chunk_document(name, text)]
    return build_index(chunks, config)
