"""SQLite implementation of the LitCabinet storage layer."""

import json
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class SQLiteStorage:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        schema = """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            chat_id INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS sessions (
            user_id INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
            state TEXT NOT NULL,
            payload TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'В работе',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS works (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'В работе',
            position INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS chapters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            work_id INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Черновик',
            word_count INTEGER NOT NULL DEFAULT 0,
            char_count INTEGER NOT NULL DEFAULT 0,
            position INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS chapter_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS ideas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
            body TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Новая',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS characters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            age TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL DEFAULT '',
            details TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS character_relations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
            second_character_id INTEGER NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
            relation_type TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS timeline_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            event_date TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            due_at TEXT,
            status TEXT NOT NULL DEFAULT 'Новая',
            reminded INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id);
        CREATE INDEX IF NOT EXISTS idx_works_project ON works(project_id);
        CREATE INDEX IF NOT EXISTS idx_chapters_work ON chapters(work_id);
        CREATE INDEX IF NOT EXISTS idx_ideas_user ON ideas(user_id);
        CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks(user_id);
        """
        with self._connection() as connection:
            connection.executescript(schema)

    @staticmethod
    def _dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    @staticmethod
    def _last_id(cursor: sqlite3.Cursor) -> int:
        last_id = cursor.lastrowid
        if last_id is None:
            raise RuntimeError("SQLite did not return an inserted row ID")
        return last_id

    def backup_bytes(self) -> bytes:
        with tempfile.TemporaryDirectory() as temporary_dir:
            backup_path = Path(temporary_dir) / "litcabinet-backup.sqlite3"
            target = sqlite3.connect(str(backup_path))
            try:
                with self._connection() as source:
                    source.backup(target)
            finally:
                target.close()
            return backup_path.read_bytes()

    def ensure_user(self, user_id: int, chat_id: int) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO users(user_id, chat_id) VALUES(?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET chat_id=excluded.chat_id",
                (user_id, chat_id),
            )

    def set_session(self, user_id: int, state: str, payload: dict[str, Any] | None = None) -> None:
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO sessions(user_id, state, payload) VALUES(?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET state=excluded.state, payload=excluded.payload, updated_at=CURRENT_TIMESTAMP",
                (user_id, state, json.dumps(payload or {}, ensure_ascii=False)),
            )

    def get_session(self, user_id: int) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT state, payload FROM sessions WHERE user_id=?", (user_id,)
            ).fetchone()
        if row is None:
            return None
        payload = json.loads(str(row["payload"]))
        return {"state": str(row["state"]), "payload": payload}

    def clear_session(self, user_id: int) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def create_project(self, user_id: int, title: str, description: str = "") -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO projects(user_id, title, description) VALUES(?, ?, ?)",
                (user_id, title, description),
            )
            return self._last_id(cursor)

    def list_projects(self, user_id: int) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM projects WHERE user_id=? AND status != 'В архиве' ORDER BY updated_at DESC, id DESC",
                (user_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_project(self, user_id: int, project_id: int) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM projects WHERE id=? AND user_id=?", (project_id, user_id)
            ).fetchone()
            return self._dict(row)

    def archive_project(self, user_id: int, project_id: int) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE projects SET status='В архиве', updated_at=CURRENT_TIMESTAMP WHERE id=? AND user_id=?",
                (project_id, user_id),
            )

    def create_work(self, user_id: int, project_id: int, title: str) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO works(project_id, title) SELECT id, ? FROM projects WHERE id=? AND user_id=?",
                (title, project_id, user_id),
            )
            if cursor.rowcount == 0:
                raise ValueError("Project not found")
            return self._last_id(cursor)

    def list_works(self, user_id: int, project_id: int) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT w.* FROM works w JOIN projects p ON p.id=w.project_id "
                "WHERE p.user_id=? AND p.id=? ORDER BY w.position, w.id",
                (user_id, project_id),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_work(self, user_id: int, work_id: int) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT w.*, p.user_id, p.title AS project_title FROM works w "
                "JOIN projects p ON p.id=w.project_id WHERE w.id=? AND p.user_id=?",
                (work_id, user_id),
            ).fetchone()
            return self._dict(row)

    def create_chapter(self, user_id: int, work_id: int, title: str, content: str = "") -> int:
        words = len(content.split())
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO chapters(work_id, title, content, word_count, char_count) "
                "SELECT ?, ?, ?, ?, ? WHERE EXISTS(SELECT 1 FROM works w JOIN projects p ON p.id=w.project_id WHERE w.id=? AND p.user_id=?)",
                (work_id, title, content, words, len(content), work_id, user_id),
            )
            if cursor.rowcount == 0:
                raise ValueError("Work not found")
            chapter_id = self._last_id(cursor)
            if content:
                connection.execute(
                    "INSERT INTO chapter_versions(chapter_id, content) VALUES(?, ?)",
                    (chapter_id, content),
                )
            return chapter_id

    def list_chapters(self, user_id: int, work_id: int) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT c.* FROM chapters c JOIN works w ON w.id=c.work_id "
                "JOIN projects p ON p.id=w.project_id WHERE p.user_id=? AND w.id=? "
                "ORDER BY c.position, c.id",
                (user_id, work_id),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_chapter(self, user_id: int, chapter_id: int) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT c.*, w.id AS work_id, w.title AS work_title, w.project_id, p.title AS project_title "
                "FROM chapters c JOIN works w ON w.id=c.work_id JOIN projects p ON p.id=w.project_id "
                "WHERE c.id=? AND p.user_id=?",
                (chapter_id, user_id),
            ).fetchone()
            return self._dict(row)

    def update_chapter_content(self, user_id: int, chapter_id: int, content: str) -> None:
        with self._connection() as connection:
            cursor = connection.execute(
                "UPDATE chapters SET content=?, word_count=?, char_count=?, updated_at=CURRENT_TIMESTAMP "
                "WHERE id=? AND EXISTS(SELECT 1 FROM works w JOIN projects p ON p.id=w.project_id "
                "WHERE w.id=chapters.work_id AND p.user_id=?)",
                (content, len(content.split()), len(content), chapter_id, user_id),
            )
            if cursor.rowcount:
                connection.execute(
                    "INSERT INTO chapter_versions(chapter_id, content) VALUES(?, ?)",
                    (chapter_id, content),
                )

    def cycle_chapter_status(self, user_id: int, chapter_id: int) -> str | None:
        statuses = ["Черновик", "На редактуре", "Готова"]
        with self._connection() as connection:
            row = connection.execute(
                "SELECT c.status FROM chapters c JOIN works w ON w.id=c.work_id "
                "JOIN projects p ON p.id=w.project_id WHERE c.id=? AND p.user_id=?",
                (chapter_id, user_id),
            ).fetchone()
            if row is None:
                return None
            current = str(row["status"])
            next_status = (
                statuses[(statuses.index(current) + 1) % len(statuses)]
                if current in statuses
                else statuses[0]
            )
            connection.execute("UPDATE chapters SET status=? WHERE id=?", (next_status, chapter_id))
            return next_status

    def create_idea(self, user_id: int, text: str, project_id: int | None = None) -> int:
        with self._connection() as connection:
            if project_id is not None:
                allowed = connection.execute(
                    "SELECT 1 FROM projects WHERE id=? AND user_id=?", (project_id, user_id)
                ).fetchone()
                if allowed is None:
                    raise ValueError("Project not found")
            cursor = connection.execute(
                "INSERT INTO ideas(user_id, project_id, body) VALUES(?, ?, ?)",
                (user_id, project_id, text),
            )
            return self._last_id(cursor)

    def list_ideas(self, user_id: int, limit: int = 10) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM ideas WHERE user_id=? ORDER BY id DESC LIMIT ?", (user_id, limit)
            ).fetchall()
            return [dict(row) for row in rows]

    def get_idea(self, user_id: int, idea_id: int) -> dict[str, Any] | None:
        with self._connection() as connection:
            return self._dict(
                connection.execute(
                    "SELECT * FROM ideas WHERE user_id=? AND id=?", (user_id, idea_id)
                ).fetchone()
            )

    def create_character(
        self,
        user_id: int,
        project_id: int | None,
        name: str,
        age: str = "",
        role: str = "",
        details: str = "",
    ) -> int:
        with self._connection() as connection:
            if project_id is not None:
                allowed = connection.execute(
                    "SELECT 1 FROM projects WHERE id=? AND user_id=?", (project_id, user_id)
                ).fetchone()
                if allowed is None:
                    raise ValueError("Project not found")
            cursor = connection.execute(
                "INSERT INTO characters(user_id, project_id, name, age, role, details) VALUES(?, ?, ?, ?, ?, ?)",
                (user_id, project_id, name, age, role, details),
            )
            return self._last_id(cursor)

    def list_characters(self, user_id: int, project_id: int | None = None) -> list[dict[str, Any]]:
        with self._connection() as connection:
            if project_id is None:
                rows = connection.execute(
                    "SELECT c.*, p.title AS project_title FROM characters c LEFT JOIN projects p ON p.id=c.project_id "
                    "WHERE c.user_id=? ORDER BY c.id DESC",
                    (user_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT c.*, p.title AS project_title FROM characters c LEFT JOIN projects p ON p.id=c.project_id "
                    "WHERE c.user_id=? AND c.project_id=? ORDER BY c.id DESC",
                    (user_id, project_id),
                ).fetchall()
            return [dict(row) for row in rows]

    def get_character(self, user_id: int, character_id: int) -> dict[str, Any] | None:
        with self._connection() as connection:
            return self._dict(
                connection.execute(
                    "SELECT * FROM characters WHERE id=? AND user_id=?", (character_id, user_id)
                ).fetchone()
            )

    def create_task(
        self, user_id: int, title: str, due_at: str | None = None, project_id: int | None = None
    ) -> int:
        with self._connection() as connection:
            if project_id is not None:
                allowed = connection.execute(
                    "SELECT 1 FROM projects WHERE id=? AND user_id=?", (project_id, user_id)
                ).fetchone()
                if allowed is None:
                    raise ValueError("Project not found")
            cursor = connection.execute(
                "INSERT INTO tasks(user_id, project_id, title, due_at) VALUES(?, ?, ?, ?)",
                (user_id, project_id, title, due_at),
            )
            return self._last_id(cursor)

    def list_tasks(self, user_id: int, limit: int = 10) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM tasks WHERE user_id=? AND status != 'Выполнена' ORDER BY "
                "CASE WHEN due_at IS NULL THEN 1 ELSE 0 END, due_at, id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def complete_task(self, user_id: int, task_id: int) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE tasks SET status='Выполнена' WHERE id=? AND user_id=?", (task_id, user_id)
            )

    def unreminded_tasks(self, user_id: int | None = None) -> list[dict[str, Any]]:
        with self._connection() as connection:
            if user_id is None:
                rows = connection.execute(
                    "SELECT tasks.*, users.chat_id FROM tasks JOIN users ON users.user_id=tasks.user_id WHERE tasks.status != 'Выполнена' AND tasks.reminded=0 AND tasks.due_at IS NOT NULL"
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT tasks.*, users.chat_id FROM tasks JOIN users ON users.user_id=tasks.user_id WHERE tasks.user_id=? AND tasks.status != 'Выполнена' AND tasks.reminded=0 AND tasks.due_at IS NOT NULL",
                    (user_id,),
                ).fetchall()
            return [dict(row) for row in rows]

    def mark_task_reminded(self, task_id: int) -> None:
        with self._connection() as connection:
            connection.execute("UPDATE tasks SET reminded=1 WHERE id=?", (task_id,))

    def create_event(self, user_id: int, project_id: int, title: str, event_date: str = "") -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                "INSERT INTO timeline_events(project_id, title, event_date) "
                "SELECT id, ?, ? FROM projects WHERE id=? AND user_id=?",
                (title, event_date, project_id, user_id),
            )
            if cursor.rowcount == 0:
                raise ValueError("Project not found")
            return self._last_id(cursor)

    def list_events(self, user_id: int, project_id: int) -> list[dict[str, Any]]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT e.* FROM timeline_events e JOIN projects p ON p.id=e.project_id "
                "WHERE p.user_id=? AND p.id=? ORDER BY e.event_date, e.id",
                (user_id, project_id),
            ).fetchall()
            return [dict(row) for row in rows]

    def search(self, user_id: int, query: str, limit: int = 20) -> list[dict[str, str]]:
        needle = f"%{query}%"
        results: list[dict[str, str]] = []
        searches = [
            (
                "Проект",
                "SELECT title AS title, description AS detail FROM projects WHERE user_id=? AND (title LIKE ? OR description LIKE ?)",
            ),
            (
                "Идея",
                "SELECT body AS title, '' AS detail FROM ideas WHERE user_id=? AND body LIKE ?",
            ),
            (
                "Персонаж",
                "SELECT name AS title, details AS detail FROM characters WHERE user_id=? AND (name LIKE ? OR details LIKE ? OR role LIKE ?)",
            ),
            (
                "Задача",
                "SELECT title AS title, '' AS detail FROM tasks WHERE user_id=? AND title LIKE ?",
            ),
        ]
        with self._connection() as connection:
            for kind, sql in searches:
                placeholders = sql.count("?") - 1
                rows = connection.execute(sql, (user_id, *([needle] * placeholders))).fetchall()
                for row in rows:
                    results.append(
                        {"kind": kind, "title": str(row["title"]), "detail": str(row["detail"])}
                    )
                    if len(results) >= limit:
                        return results
            rows = connection.execute(
                "SELECT c.title, substr(c.content, 1, 300) AS detail FROM chapters c "
                "JOIN works w ON w.id=c.work_id JOIN projects p ON p.id=w.project_id "
                "WHERE p.user_id=? AND (c.title LIKE ? OR c.content LIKE ?) LIMIT ?",
                (user_id, needle, needle, limit - len(results)),
            ).fetchall()
            results.extend(
                {"kind": "Глава", "title": str(row["title"]), "detail": str(row["detail"])}
                for row in rows
            )
        return results[:limit]

    def stats(self, user_id: int) -> dict[str, int]:
        with self._connection() as connection:
            project_row = connection.execute(
                "SELECT COUNT(*) FROM projects WHERE user_id=? AND status!='В архиве'", (user_id,)
            ).fetchone()
            idea_row = connection.execute(
                "SELECT COUNT(*) FROM ideas WHERE user_id=?", (user_id,)
            ).fetchone()
            character_row = connection.execute(
                "SELECT COUNT(*) FROM characters WHERE user_id=?", (user_id,)
            ).fetchone()
            task_row = connection.execute(
                "SELECT COUNT(*) FROM tasks WHERE user_id=? AND status!='Выполнена'", (user_id,)
            ).fetchone()
            chapter_data = connection.execute(
                "SELECT COUNT(*) AS count, COALESCE(SUM(c.word_count),0) AS words, "
                "SUM(CASE WHEN c.status='Готова' THEN 1 ELSE 0 END) AS ready "
                "FROM chapters c JOIN works w ON w.id=c.work_id JOIN projects p ON p.id=w.project_id "
                "WHERE p.user_id=?",
                (user_id,),
            ).fetchone()
            work_row = connection.execute(
                "SELECT COUNT(*) FROM works w JOIN projects p ON p.id=w.project_id WHERE p.user_id=?",
                (user_id,),
            ).fetchone()
            assert project_row is not None and idea_row is not None
            assert character_row is not None and task_row is not None
            assert chapter_data is not None and work_row is not None
            return {
                "projects": int(project_row[0]),
                "works": int(work_row[0]),
                "chapters": int(chapter_data["count"]),
                "words": int(chapter_data["words"]),
                "ready_chapters": int(chapter_data["ready"] or 0),
                "ideas": int(idea_row[0]),
                "characters": int(character_row[0]),
                "open_tasks": int(task_row[0]),
            }

    def export_project(self, user_id: int, project_id: int) -> str | None:
        project = self.get_project(user_id, project_id)
        if project is None:
            return None
        lines = [
            f"# {project['title']}",
            "",
            str(project.get("description", "")),
            "",
            f"Статус: {project['status']}",
            "",
        ]
        for work in self.list_works(user_id, project_id):
            lines.extend([f"## {work['title']}", ""])
            for chapter in self.list_chapters(user_id, int(work["id"])):
                lines.extend(
                    [
                        f"### {chapter['title']}",
                        f"Статус: {chapter['status']} · Слов: {chapter['word_count']}",
                        "",
                        str(chapter["content"]),
                        "",
                    ]
                )
        lines.extend(["## Персонажи", ""])
        for character in self.list_characters(user_id, project_id):
            lines.extend(
                [
                    f"### {character['name']}",
                    f"Возраст: {character['age'] or 'не указан'}",
                    f"Роль: {character['role'] or 'не указана'}",
                    str(character["details"]),
                    "",
                ]
            )
        lines.extend(["## События", ""])
        for event in self.list_events(user_id, project_id):
            date = f" ({event['event_date']})" if event["event_date"] else ""
            lines.append(f"- {event['title']}{date}")
        return "\n".join(lines).strip() + "\n"
