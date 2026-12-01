"""Small Telegram Bot API client implemented with the Python standard library."""

import json
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

from bot.messenger import Messenger


class TelegramAPIError(RuntimeError):
    """Raised when Telegram returns ok=false or an HTTP error."""


class TelegramMessenger(Messenger):
    def __init__(self, token: str, base_url: str) -> None:
        if not token:
            raise ValueError("TELEGRAM_TOKEN is empty")
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise ValueError("TELEGRAM_BASE_URL must be an HTTP(S) URL")
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.api_url = f"{self.base_url}/bot{token}"

    def _request(
        self,
        method: str,
        params: dict[str, str | int] | None = None,
        body: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.api_url}/{method}"
        if params:
            url = f"{url}?{urlencode(params)}"
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {} if data is None else {"Content-Type": "application/json"}
        request = Request(url, data=data, headers=headers)
        try:
            with urlopen(request, timeout=70) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as error:
            raise TelegramAPIError(f"Telegram request {method} failed: {error}") from error
        if not isinstance(payload, dict) or not payload.get("ok"):
            description = (
                payload.get("description", "Unknown Telegram API error")
                if isinstance(payload, dict)
                else "Invalid API response"
            )
            raise TelegramAPIError(str(description))
        return payload.get("result")

    def get_updates(
        self,
        offset: int,
        timeout: int = 30,
        limit: int = 100,
        allowed_updates: Sequence[str] = ("message", "callback_query"),
    ) -> list[dict[str, Any]]:
        result = self._request(
            "getUpdates",
            params={
                "offset": offset,
                "timeout": timeout,
                "limit": limit,
                "allowed_updates": json.dumps(list(allowed_updates), separators=(",", ":")),
            },
        )
        return result if isinstance(result, list) else []

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if reply_markup is not None:
            body["reply_markup"] = reply_markup
        result = self._request("sendMessage", body=body)
        return result if isinstance(result, dict) else {}

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": "HTML",
        }
        if reply_markup is not None:
            body["reply_markup"] = reply_markup
        result = self._request("editMessageText", body=body)
        return result if isinstance(result, dict) else {}

    def answer_callback_query(self, callback_query_id: str) -> None:
        self._request("answerCallbackQuery", body={"callback_query_id": callback_query_id})

    def download_document(self, file_id: str) -> tuple[str, bytes]:
        result = self._request("getFile", params={"file_id": file_id})
        if not isinstance(result, dict) or not isinstance(result.get("file_path"), str):
            raise TelegramAPIError("Telegram did not return a file path")
        file_path = str(result["file_path"])
        request = Request(f"{self.base_url}/file/bot{self.token}/{file_path}")
        try:
            with urlopen(request, timeout=70) as response:
                content = response.read()
        except Exception as error:
            raise TelegramAPIError(f"Telegram file download failed: {error}") from error
        return file_path.rsplit("/", 1)[-1], content

    def send_document(
        self,
        chat_id: int,
        filename: str,
        content: bytes,
        caption: str | None = None,
    ) -> None:
        boundary = f"----LitCabinet{uuid4().hex}"
        parts = [
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="chat_id"\r\n\r\n'
                f"{chat_id}\r\n"
            ).encode()
        ]
        if caption:
            parts.append(
                (
                    f"--{boundary}\r\n"
                    'Content-Disposition: form-data; name="caption"\r\n\r\n'
                    f"{caption}\r\n"
                ).encode()
            )
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="document"; filename="{filename}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode()
            + content
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        request = Request(
            f"{self.api_url}/sendDocument",
            data=b"".join(parts),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urlopen(request, timeout=70) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as error:
            raise TelegramAPIError(f"Telegram document upload failed: {error}") from error
        if not isinstance(payload, dict) or not payload.get("ok"):
            description = (
                payload.get("description", "Unknown Telegram API error")
                if isinstance(payload, dict)
                else "Invalid API response"
            )
            raise TelegramAPIError(str(description))
