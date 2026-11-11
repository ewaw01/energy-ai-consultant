"""Маркер «модуль ещё не реализован».

Заглушки бросают `NotReady`. `engine.answer()` превращает его в безопасный
ответ с причиной `STUB`, а не в падение. Когда владелец трека реализует
функцию, вызов `not_ready(...)` из неё убирается.

ВАЖНО: этот файл лежит в корне — он попадает в ZIP-сабмит вместе с
остальными корневыми .py (см. Технический регламент, §4).
"""

from __future__ import annotations

from typing import NoReturn


class NotReady(NotImplementedError):
    """Функция-заглушка из каркаса (PR «bootstrap»)."""


def not_ready(what: str, owner: str, task: str) -> NoReturn:
    raise NotReady(f"{what}: не реализовано — {owner}, задача {task} (docs/plan.md)")
