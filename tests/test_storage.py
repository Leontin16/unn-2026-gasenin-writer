"""Tests for SQLite persistence and per-user data isolation."""

import tempfile
import unittest
from pathlib import Path

from bot.sqlite_storage import SQLiteStorage


class SQLiteStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = SQLiteStorage(str(Path(self.temp_dir.name) / "test.sqlite3"))
        self.storage.ensure_user(100, 100)
        self.storage.ensure_user(200, 200)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_projects_are_isolated_by_user(self) -> None:
        self.storage.create_project(100, "Мой роман")
        self.assertEqual(len(self.storage.list_projects(100)), 1)
        self.assertEqual(self.storage.list_projects(200), [])

    def test_chapter_word_and_character_counts(self) -> None:
        project_id = self.storage.create_project(100, "Проект")
        work_id = self.storage.create_work(100, project_id, "Рассказ")
        chapter_id = self.storage.create_chapter(100, work_id, "Глава 1", "Раз два три")
        chapter = self.storage.get_chapter(100, chapter_id)
        self.assertIsNotNone(chapter)
        assert chapter is not None
        self.assertEqual(chapter["word_count"], 3)
        self.assertEqual(chapter["char_count"], len("Раз два три"))

    def test_chapter_edits_create_versions_and_update_counts(self) -> None:
        project_id = self.storage.create_project(100, "Проект")
        work_id = self.storage.create_work(100, project_id, "Рассказ")
        chapter_id = self.storage.create_chapter(100, work_id, "Глава", "Старый текст")
        self.storage.update_chapter_content(100, chapter_id, "Новый текст состоит из слов")
        chapter = self.storage.get_chapter(100, chapter_id)
        assert chapter is not None
        self.assertEqual(chapter["word_count"], 5)
        self.assertEqual(chapter["content"], "Новый текст состоит из слов")

    def test_other_user_cannot_read_or_edit_chapter(self) -> None:
        project_id = self.storage.create_project(100, "Личный проект")
        work_id = self.storage.create_work(100, project_id, "Рассказ")
        chapter_id = self.storage.create_chapter(100, work_id, "Глава", "Секрет")
        self.assertIsNone(self.storage.get_chapter(200, chapter_id))
        self.storage.update_chapter_content(200, chapter_id, "Подмена")
        own = self.storage.get_chapter(100, chapter_id)
        assert own is not None
        self.assertEqual(own["content"], "Секрет")

    def test_session_is_persistent(self) -> None:
        self.storage.set_session(100, "chapter_title", {"work_id": 7})
        self.assertEqual(
            self.storage.get_session(100), {"state": "chapter_title", "payload": {"work_id": 7}}
        )

    def test_export_contains_project_and_chapter_text(self) -> None:
        project_id = self.storage.create_project(100, "Снежная история", "Описание")
        work_id = self.storage.create_work(100, project_id, "Снегопад")
        self.storage.create_chapter(100, work_id, "Глава 1", "Белый снег")
        exported = self.storage.export_project(100, project_id)
        assert exported is not None
        self.assertIn("Снежная история", exported)
        self.assertIn("Белый снег", exported)

    def test_stats_count_written_words(self) -> None:
        project_id = self.storage.create_project(100, "Проект")
        work_id = self.storage.create_work(100, project_id, "Рассказ")
        self.storage.create_chapter(100, work_id, "Глава", "Раз два три четыре")
        self.assertEqual(self.storage.stats(100)["words"], 4)


if __name__ == "__main__":
    unittest.main()
