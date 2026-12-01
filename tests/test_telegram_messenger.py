"""Tests for Telegram API request serialization."""

import json
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from bot.telegram_messenger import TelegramMessenger


class TelegramMessengerTests(unittest.TestCase):
    def test_get_updates_serializes_allowed_updates_as_json(self) -> None:
        messenger = TelegramMessenger("token", "https://api.example.test")
        response = MagicMock()
        response.read.return_value = b'{"ok":true,"result":[]}'
        response.__enter__.return_value = response
        with patch("bot.telegram_messenger.urlopen", return_value=response) as mocked:
            messenger.get_updates(
                0, timeout=30, limit=100, allowed_updates=("message", "callback_query")
            )
        request = mocked.call_args.args[0]
        query = parse_qs(urlsplit(request.full_url).query)
        self.assertEqual(query["offset"], ["0"])
        self.assertEqual(query["limit"], ["100"])
        self.assertEqual(json.loads(query["allowed_updates"][0]), ["message", "callback_query"])

    def test_download_document_fetches_file_path_then_bytes(self) -> None:
        messenger = TelegramMessenger("token", "https://api.example.test")
        metadata_response = MagicMock()
        metadata_response.read.return_value = (
            b'{"ok":true,"result":{"file_path":"documents/chapter.docx"}}'
        )
        metadata_response.__enter__.return_value = metadata_response
        file_response = MagicMock()
        file_response.read.return_value = b"docx-bytes"
        file_response.__enter__.return_value = file_response
        with patch(
            "bot.telegram_messenger.urlopen",
            side_effect=[metadata_response, file_response],
        ) as mocked:
            filename, content = messenger.download_document("file-id")
        self.assertEqual(filename, "chapter.docx")
        self.assertEqual(content, b"docx-bytes")
        self.assertIn("/getFile?file_id=file-id", mocked.call_args_list[0].args[0].full_url)
        self.assertIn(
            "/file/bottoken/documents/chapter.docx", mocked.call_args_list[1].args[0].full_url
        )

    def test_send_message_posts_json(self) -> None:
        messenger = TelegramMessenger("token", "https://api.example.test")
        response = MagicMock()
        response.read.return_value = b'{"ok":true,"result":{"message_id":1}}'
        response.__enter__.return_value = response
        with patch("bot.telegram_messenger.urlopen", return_value=response) as mocked:
            result = messenger.send_message(123, "hello")
        request = mocked.call_args.args[0]
        self.assertEqual(
            json.loads(request.data.decode("utf-8")),
            {"chat_id": 123, "text": "hello", "parse_mode": "HTML"},
        )
        self.assertEqual(result["message_id"], 1)


if __name__ == "__main__":
    unittest.main()
