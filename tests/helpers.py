"""Test doubles shared by the unit tests."""

from collections.abc import Sequence
from typing import Any


class FakeMessenger:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str, dict[str, Any] | None]] = []
        self.edited: list[tuple[int, int, str, dict[str, Any] | None]] = []
        self.answered: list[str] = []
        self.documents: list[tuple[int, str, bytes, str | None]] = []
        self.downloaded_document: tuple[str, bytes] = ("chapter.txt", b"Imported chapter text")
        self.updates: list[dict[str, Any]] = []
        self.get_updates_calls: list[dict[str, Any]] = []

    def get_updates(
        self,
        offset: int,
        timeout: int = 30,
        limit: int = 100,
        allowed_updates: Sequence[str] = ("message", "callback_query"),
    ) -> list[dict[str, Any]]:
        self.get_updates_calls.append(
            {
                "offset": offset,
                "timeout": timeout,
                "limit": limit,
                "allowed_updates": list(allowed_updates),
            }
        )
        result = self.updates
        self.updates = []
        return result

    def send_message(
        self, chat_id: int, text: str, reply_markup: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self.sent.append((chat_id, text, reply_markup))
        return {"message_id": len(self.sent)}

    def edit_message_text(
        self, chat_id: int, message_id: int, text: str, reply_markup: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self.edited.append((chat_id, message_id, text, reply_markup))
        return {"message_id": message_id}

    def answer_callback_query(self, callback_query_id: str) -> None:
        self.answered.append(callback_query_id)

    def download_document(self, file_id: str) -> tuple[str, bytes]:
        _ = file_id
        return self.downloaded_document

    def send_document(
        self, chat_id: int, filename: str, content: bytes, caption: str | None = None
    ) -> None:
        self.documents.append((chat_id, filename, content, caption))
