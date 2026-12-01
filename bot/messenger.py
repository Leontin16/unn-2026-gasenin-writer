"""Telegram transport interface."""

from collections.abc import Sequence
from typing import Any, Protocol


class Messenger(Protocol):
    def get_updates(
        self,
        offset: int,
        timeout: int = 30,
        limit: int = 100,
        allowed_updates: Sequence[str] = ("message", "callback_query"),
    ) -> list[dict[str, Any]]: ...

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def answer_callback_query(self, callback_query_id: str) -> None: ...

    def download_document(self, file_id: str) -> tuple[str, bytes]: ...

    def send_document(
        self,
        chat_id: int,
        filename: str,
        content: bytes,
        caption: str | None = None,
    ) -> None: ...
