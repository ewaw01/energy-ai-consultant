"""Поиск по базе знаний (RAG-часть без генерации).

Владелец — Соня (задачи 1.1–1.3; docs/tasks/sonya.md).

Пайплайн: документы -> чанки -> гибридный поиск (BM25 + эмбеддинги)
-> необязательный реранкер -> лучшие фрагменты.

Ограничения кейса:
- факты о продуктах Energytool — только из этой базы (ограничение 2);
- в ZIP-сабмит индексы и данные НЕ включаются: база приходит на платформе
  как knowledge-base.zip в DATA_DIR (регламент §2, §4);
- разрешено заранее рассчитать эмбеддинги и включить готовый индекс
  в решение (PDF «Пространство решений», п.1) — но не в ZIP, см. регламент.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from _stub import not_ready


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
    not_ready("retrieval.load_documents", "Соня", "1.1")


def chunk_document(name: str, text: str) -> list[Chunk]:
    """Режет документ на фрагменты по структуре Markdown (заголовки),
    а не по фиксированной длине — в файлах базы осмысленные разделы.
    """
    not_ready("retrieval.chunk_document", "Соня", "1.1")


def build_index(chunks: list[Chunk], config) -> "Index":
    """Строит поисковый индекс: BM25 + векторный (эмбеддинги bge-m3)."""
    not_ready("retrieval.build_index", "Соня", "1.2")


class Index:
    """Индекс по чанкам базы знаний."""

    def search(self, query: str, config, top_k: int | None = None) -> list[Chunk]:
        """Гибридный поиск: BM25 ∪ векторный -> слияние -> (опц.) реранкер.

        Возвращает до top_k лучших фрагментов (по умолчанию config.top_k).
        """
        not_ready("retrieval.Index.search", "Соня", "1.2")
