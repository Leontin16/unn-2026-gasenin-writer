"""Inline keyboard builders."""

from typing import Any


def keyboard(*rows: list[tuple[str, str]]) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [{"text": text, "callback_data": data} for text, data in row] for row in rows
        ]
    }


def main_keyboard() -> dict[str, Any]:
    return keyboard(
        [("📚 Проекты", "m:projects"), ("💡 Идеи", "m:ideas")],
        [("👤 Персонажи", "m:characters"), ("✅ Задачи", "m:tasks")],
        [("🔎 Поиск", "f:search"), ("📊 Статистика", "m:stats")],
        [("💾 Резервная копия", "m:backup"), ("❔ Помощь", "m:help")],
    )
