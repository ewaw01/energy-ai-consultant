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
    def test_flag_on_by_default(self, monkeypatch):
        """Без DISABLE_THINKING в окружении флаг включён (D-16)."""
        monkeypatch.delenv("DISABLE_THINKING", raising=False)
        assert llm_client.load_config().disable_thinking is True

    def test_flag_explicit_off(self, monkeypatch):
        monkeypatch.setenv("DISABLE_THINKING", "0")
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
        assert bodies[0]["reasoning_effort"] == "none"

    def test_retry_only_reasoning_effort_rejected(self, monkeypatch):
        """Прокси принимает chat_template_kwargs, но не reasoning_effort —
        один повтор без reasoning_effort (замер Cloud.ru, 16.11)."""
        bodies = []

        def rejecting_post(client, config, endpoint, body):
            bodies.append(dict(body))
            if "reasoning_effort" in body:
                raise RuntimeError("LLM API /chat/completions: HTTP 400")
            return {"choices": [{"message": {"content": "ok"}}]}

        monkeypatch.setattr(llm_client, "_post", rejecting_post)
        text = llm_client.chat(_config(True), [{"role": "user", "content": "hi"}])
        assert text == "ok"
        assert len(bodies) == 2
        assert "chat_template_kwargs" in bodies[1]

    def test_retry_without_kwargs_on_rejection(self, monkeypatch):
        """Прокси не принял оба anti-reasoning параметра — двухступенчатый
        fallback: сначала сбрасываем reasoning_effort, затем chat_template_kwargs."""
        bodies = []

        def rejecting_post(client, config, endpoint, body):
            bodies.append(dict(body))
            if "chat_template_kwargs" in body:
                raise RuntimeError("LLM API /chat/completions: HTTP 400")
            return {"choices": [{"message": {"content": "ok"}}]}

        monkeypatch.setattr(llm_client, "_post", rejecting_post)
        text = llm_client.chat(_config(True), [{"role": "user", "content": "hi"}])
        assert text == "ok"
        assert len(bodies) == 3
        assert "reasoning_effort" in bodies[0] and "chat_template_kwargs" in bodies[0]
        assert "reasoning_effort" not in bodies[1] and "chat_template_kwargs" in bodies[1]
        assert "reasoning_effort" not in bodies[2] and "chat_template_kwargs" not in bodies[2]

    def test_no_retry_when_flag_off(self, monkeypatch):
        def rejecting_post(client, config, endpoint, body):
            raise RuntimeError("LLM API /chat/completions: HTTP 400")

        monkeypatch.setattr(llm_client, "_post", rejecting_post)
        try:
            llm_client.chat(_config(False), [{"role": "user", "content": "hi"}])
            raise AssertionError("ожидали RuntimeError")
        except RuntimeError:
            pass
