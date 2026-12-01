"""Tests for the Telegram application dispatcher."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from bot.dispatcher import Dispatcher
from bot.sqlite_storage import SQLiteStorage
from tests.helpers import FakeMessenger


def message(user_id: int, text: str, chat_id: int | None = None) -> dict[str, Any]:
    return {"message": {"from": {"id": user_id}, "chat": {"id": chat_id or user_id}, "text": text}}


def callback(user_id: int, data: str, callback_id: str = "cb-1") -> dict[str, Any]:
    return {
        "callback_query": {
            "id": callback_id,
            "from": {"id": user_id},
            "data": data,
            "message": {"message_id": 1, "chat": {"id": user_id}},
        }
    }


class DispatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = SQLiteStorage(str(Path(self.temp_dir.name) / "test.sqlite3"))
        self.messenger = FakeMessenger()
        self.dispatcher = Dispatcher(self.messenger, self.storage)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_start_shows_main_menu(self) -> None:
        self.dispatcher.handle_update(message(100, "/start"))
        self.assertIn("ЛитКабинет", self.messenger.sent[-1][1])
        self.assertIsNotNone(self.messenger.sent[-1][2])

    def test_plain_text_is_saved_as_idea(self) -> None:
        self.dispatcher.handle_update(message(100, "Сцена у старого вокзала"))
        ideas = self.storage.list_ideas(100)
        self.assertEqual(len(ideas), 1)
        self.assertEqual(ideas[0]["body"], "Сцена у старого вокзала")

    def test_new_project_flow(self) -> None:
        self.dispatcher.handle_update(message(100, "/start"))
        self.dispatcher.handle_update(callback(100, "f:project"))
        self.dispatcher.handle_update(message(100, "Мой рассказ | История о зиме"))
        projects = self.storage.list_projects(100)
        self.assertEqual(projects[0]["title"], "Мой рассказ")
        self.assertEqual(projects[0]["description"], "История о зиме")

    def test_callback_is_answered_once_and_edits_menu(self) -> None:
        self.dispatcher.handle_update(callback(100, "m:home"))
        self.assertEqual(self.messenger.answered, ["cb-1"])
        self.assertEqual(len(self.messenger.edited), 1)

    def test_chapter_creation_flow(self) -> None:
        self.storage.ensure_user(100, 100)
        project_id = self.storage.create_project(100, "Проект")
        work_id = self.storage.create_work(100, project_id, "Рассказ")
        self.dispatcher.handle_update(callback(100, f"f:chapter:{work_id}"))
        self.dispatcher.handle_update(message(100, "Первая глава"))
        self.dispatcher.handle_update(message(100, "Однажды вечером герой вышел из дома."))
        chapters = self.storage.list_chapters(100, work_id)
        self.assertEqual(len(chapters), 1)
        self.assertEqual(chapters[0]["title"], "Первая глава")
        self.assertEqual(chapters[0]["word_count"], 6)

    def test_non_text_message_is_ignored(self) -> None:
        self.dispatcher.handle_update(
            {"message": {"from": {"id": 100}, "chat": {"id": 100}, "sticker": {"file_id": "x"}}}
        )
        self.assertEqual(self.messenger.sent, [])

    def test_cancel_clears_conversation(self) -> None:
        self.storage.ensure_user(100, 100)
        self.storage.set_session(100, "idea")
        self.dispatcher.handle_update(message(100, "/cancel"))
        self.assertIsNone(self.storage.get_session(100))

    def test_backup_sends_sqlite_file(self) -> None:
        self.storage.ensure_user(100, 100)
        self.storage.create_project(100, "Резервируемый проект")
        self.dispatcher.handle_update(callback(100, "m:backup"))
        self.assertEqual(self.messenger.documents[0][1], "litcabinet-backup.sqlite3")
        self.assertTrue(self.messenger.documents[0][2].startswith(b"SQLite format 3"))

    def test_export_sends_markdown_document(self) -> None:
        self.storage.ensure_user(100, 100)
        project_id = self.storage.create_project(100, "Экспортируемый проект")
        self.dispatcher.handle_update(callback(100, f"export:{project_id}"))
        self.assertEqual(len(self.messenger.documents), 1)
        self.assertIn("Экспортируемый проект", self.messenger.documents[0][2].decode("utf-8"))

    def test_project_character_menu_lists_only_project_characters(self) -> None:
        self.storage.ensure_user(100, 100)
        project_a = self.storage.create_project(100, "Первый проект")
        project_b = self.storage.create_project(100, "Второй проект")
        self.storage.create_character(100, project_a, "Герой первого")
        self.storage.create_character(100, project_b, "Герой второго")
        self.dispatcher.handle_update(callback(100, f"pc:{project_a}"))
        markup = self.messenger.edited[-1][3]
        assert markup is not None
        buttons = [button["text"] for row in markup["inline_keyboard"] for button in row]
        self.assertTrue(any("Герой первого" in button for button in buttons))
        self.assertFalse(any("Герой второго" in button for button in buttons))

    def test_document_can_be_imported_as_new_chapter(self) -> None:
        self.storage.ensure_user(100, 100)
        project_id = self.storage.create_project(100, "Проект")
        work_id = self.storage.create_work(100, project_id, "Рассказ")
        self.storage.set_session(
            100, "chapter_content", {"work_id": work_id, "title": "Импортированная глава"}
        )
        self.messenger.downloaded_document = (
            "chapter.txt",
            "Текст из файла для главы".encode(),
        )
        self.dispatcher.handle_update(
            {
                "message": {
                    "from": {"id": 100},
                    "chat": {"id": 100},
                    "document": {"file_id": "file-1", "file_name": "chapter.txt", "file_size": 30},
                }
            }
        )
        chapters = self.storage.list_chapters(100, work_id)
        self.assertEqual(chapters[0]["content"], "Текст из файла для главы")
        self.assertIsNone(self.storage.get_session(100))

    def test_due_task_reminder_uses_saved_chat_id(self) -> None:
        self.storage.ensure_user(100, 900)
        due_at = (datetime.now().astimezone() - timedelta(minutes=1)).isoformat(timespec="minutes")
        task_id = self.storage.create_task(100, "Проверить черновик", due_at)
        self.dispatcher.notify_due_tasks()
        self.assertEqual(self.messenger.sent[-1][0], 900)
        self.assertIn("Проверить черновик", self.messenger.sent[-1][1])
        self.assertFalse(any(task["id"] == task_id for task in self.storage.unreminded_tasks()))


if __name__ == "__main__":
    unittest.main()
