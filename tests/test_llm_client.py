"""Офлайн-тесты llm_client.py (задача 1.4, флаг DISABLE_THINKING).

Сеть не нужна: HTTP-слой подменяется.
"""

from __future__ import annotations

import llm_client


def _config(disable_thinking: bool) -> llm_client.ModelConfig:
    return llm_client.ModelConfig(
        base_url="http://test", api_key="key", llm_model="m", emb_model="e",
        reranker_model="r", temperature=0.0, max_tokens=512, max_workers=1,
        top_k=5, reranker_top_n=4, disable_thinking=disable_thinking,
    )


def _capture_post(monkeypatch):
    """Подменяет _post, возвращает список перехваченных тел запросов."""
    bodies = []

    def fake_post(client, config, endpoint, body):
        bodies.append(body)
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(llm_client, "_post", fake_post)
    return bodies


class TestDisableThinking:
    def test_flag_off_by_default(self, monkeypatch):
        """Без DISABLE_THINKING в окружении флаг выключен (поведение платформы)."""
        for name in ("DISABLE_THINKING",):
            monkeypatch.delenv(name, raising=False)
        assert llm_client.load_config().disable_thinking is False

    def test_flag_from_env(self, monkeypatch):
        monkeypatch.setenv("DISABLE_THINKING", "1")
        assert llm_client.load_config().disable_thinking is True

    def test_payload_without_flag(self, monkeypatch):
        bodies = _capture_post(monkeypatch)
        llm_client.chat(_config(False), [{"role": "user", "content": "hi"}])
        assert "chat_template_kwargs" not in bodies[0]

    def test_payload_with_flag(self, monkeypatch):
        bodies = _capture_post(monkeypatch)
        llm_client.chat(_config(True), [{"role": "user", "content": "hi"}])
        assert bodies[0]["chat_template_kwargs"] == {"enable_thinking": False}
