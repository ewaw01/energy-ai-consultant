"""Офлайн-тесты retrieval.py (задачи 1.1–1.3).

Запуск: python -m pytest tests/test_retrieval.py -q
Сеть и API моделей не нужны: все тесты работают на BM25-only конфиге.
"""

from __future__ import annotations

import zipfile

import pytest

import llm_client
import retrieval


def _offline_config() -> llm_client.ModelConfig:
    """Конфиг без доступа к API: ready=False -> только BM25, без сети."""
    return llm_client.ModelConfig(
        base_url="",
        api_key="",
        llm_model="test-llm",
        emb_model="test-emb",
        reranker_model="test-reranker",
        temperature=0.0,
        max_tokens=512,
        max_workers=1,
        top_k=5,
        reranker_top_n=4,
    )


def _make_zip(tmp_path, files: dict[str, str]) -> str:
    archive = tmp_path / "knowledge-base.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return str(archive)


SOLAR_MD = """# Солнечная генерация

## Что такое солнечная электростанция

Солнечная электростанция преобразует солнечное излучение в электроэнергию
с помощью фотоэлектрических модулей. Станция включает инверторы,
систему крепления и оборудование учёта.

## Сколько стоит установка

Стоимость зависит от мощности станции, типа модулей и условий монтажа.
Ориентировочный диапазон — от нескольких сотен тысяч рублей
для небольших объектов.
"""

ASKUE_MD = """# АСКУЭ

## Назначение системы

АСКУЭ автоматизирует сбор показаний приборов учёта электроэнергии
и передачу данных в биллинг. Система снижает потери и ошибки учёта.
"""


class TestLoadDocuments:
    def test_reads_md_and_skips_macosx(self, tmp_path):
        archive = _make_zip(tmp_path, {
            "20-products/23-solar.md": SOLAR_MD,
            "10-energy/askue.md": ASKUE_MD,
            "__MACOSX/20-products/._23-solar.md": "junk",
            "notes/readme.bin": "not-text",
        })
        docs = retrieval.load_documents(archive)
        names = [name for name, _ in docs]
        assert "20-products/23-solar.md" in names
        assert "10-energy/askue.md" in names
        assert all(not n.startswith("__MACOSX") for n in names)
        assert "notes/readme.bin" not in names
        assert len(docs) == 2

    def test_skips_empty_files(self, tmp_path):
        archive = _make_zip(tmp_path, {
            "a.md": "  \n  ",
            "b.md": "Содержимое документа",
        })
        docs = retrieval.load_documents(archive)
        assert [name for name, _ in docs] == ["b.md"]

    def test_raises_on_empty_archive(self, tmp_path):
        archive = _make_zip(tmp_path, {"__MACOSX/x.md": "junk"})
        with pytest.raises(ValueError):
            retrieval.load_documents(archive)


class TestChunkDocument:
    def test_splits_by_headings(self):
        chunks = retrieval.chunk_document("23-solar.md", SOLAR_MD)
        assert len(chunks) >= 2
        assert all(c.doc_name == "23-solar.md" for c in chunks)
        assert all(c.text.strip() for c in chunks)
        headings = [c.meta["heading"] for c in chunks]
        assert any("солнечн" in h.lower() for h in headings)

    def test_long_document_stays_within_max(self):
        paragraph = ("Длинный абзац про электроэнергию и тарифы. " * 30).strip()
        text = "## Раздел\n\n" + "\n\n".join([paragraph] * 6)
        chunks = retrieval.chunk_document("big.md", text)
        assert len(chunks) > 1
        for c in chunks:
            assert len(c.text) <= retrieval.CHUNK_MAX + 200  # + заголовок раздела

    def test_no_empty_chunks_on_real_like_input(self):
        text = "# Заголовок\n\n\n\n## Пустой раздел\n\n## Нормальный\n\nТекст раздела."
        chunks = retrieval.chunk_document("doc.md", text)
        assert chunks
        assert all(c.text.strip() for c in chunks)


class TestSearch:
    @pytest.fixture()
    def index(self, tmp_path):
        archive = _make_zip(tmp_path, {
            "23-solar.md": SOLAR_MD,
            "22-askue.md": ASKUE_MD,
        })
        chunks = [
            chunk
            for name, text in retrieval.load_documents(archive)
            for chunk in retrieval.chunk_document(name, text)
        ]
        return retrieval.build_index(chunks, _offline_config())

    def test_bm25_finds_relevant_chunk(self, index):
        results = index.search("сколько стоит солнечная электростанция",
                               _offline_config(), top_k=3)
        assert results
        assert results[0].doc_name == "23-solar.md"

    def test_bm25_second_topic(self, index):
        results = index.search("сбор показаний приборов учёта",
                               _offline_config(), top_k=3)
        assert results
        assert results[0].doc_name == "22-askue.md"

    def test_top_k_respected(self, index):
        results = index.search("энергия", _offline_config(), top_k=1)
        assert len(results) == 1

    def test_empty_query_does_not_crash(self, index):
        results = index.search("", _offline_config(), top_k=3)
        assert isinstance(results, list)


class TestEndToEnd:
    def test_build_index_from_kb(self, tmp_path):
        archive = _make_zip(tmp_path, {
            "23-solar.md": SOLAR_MD,
            "22-askue.md": ASKUE_MD,
        })
        index = retrieval.build_index_from_kb(archive, _offline_config())
        results = index.search("инверторы для солнечной станции",
                               _offline_config(), top_k=2)
        assert results
        assert any(r.doc_name == "23-solar.md" for r in results)
