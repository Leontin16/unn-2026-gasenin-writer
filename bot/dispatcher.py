"""Telegram update dispatcher and LitCabinet application logic."""

from datetime import datetime
from html import escape
from typing import Any

from bot.document_parser import extract_document_text
from bot.keyboards import keyboard, main_keyboard
from bot.messenger import Messenger
from bot.storage import Storage


class Dispatcher:
    def __init__(self, messenger: Messenger, storage: Storage) -> None:
        self.messenger = messenger
        self.storage = storage

    def handle_update(self, update: dict[str, Any]) -> None:
        message = update.get("message")
        if isinstance(message, dict):
            self._handle_message(message)
            return
        callback = update.get("callback_query")
        if isinstance(callback, dict):
            self._handle_callback(callback)

    def _handle_message(self, message: dict[str, Any]) -> None:
        sender = message.get("from")
        chat = message.get("chat")
        if not isinstance(sender, dict) or not isinstance(chat, dict):
            return
        user_id = sender.get("id")
        chat_id = chat.get("id")
        if not isinstance(user_id, int) or not isinstance(chat_id, int):
            return
        self.storage.ensure_user(user_id, chat_id)
        document = message.get("document")
        if isinstance(document, dict):
            self._handle_document(user_id, chat_id, document)
            return
        text = message.get("text")
        if not isinstance(text, str):
            return
        text = text.strip()
        if not text:
            return
        if text == "/cancel":
            self.storage.clear_session(user_id)
            self._send(chat_id, "Действие отменено.", main_keyboard())
            return
        if text.startswith("/start") or text == "/help":
            self.storage.clear_session(user_id)
            self._show_home(chat_id)
            return

        session = self.storage.get_session(user_id)
        if session is not None:
            self._handle_session(user_id, chat_id, text, session)
            return
        if text == "/projects":
            self._show_projects(user_id, chat_id)
        elif text == "/ideas":
            self._show_ideas(user_id, chat_id)
        elif text == "/characters":
            self._show_characters(user_id, chat_id)
        elif text == "/tasks":
            self._show_tasks(user_id, chat_id)
        elif text == "/stats":
            self._show_stats(user_id, chat_id)
        elif text == "/search":
            self.storage.set_session(user_id, "search")
            self._send(chat_id, "Отправь фразу для поиска.\n\n/cancel — отмена.")
        elif text.startswith("/search "):
            self._show_search(user_id, chat_id, text[8:].strip())
        else:
            idea_id = self.storage.create_idea(user_id, text)
            self._send(
                chat_id,
                f"💡 Сохранил в банк идей (№{idea_id}).\n\nОткрой «Идеи», чтобы посмотреть запись.",
                main_keyboard(),
            )

    def _handle_document(self, user_id: int, chat_id: int, document: dict[str, Any]) -> None:
        session = self.storage.get_session(user_id)
        if session is None or session.get("state") != "chapter_content":
            return
        file_id = document.get("file_id")
        file_size = document.get("file_size", 0)
        payload = session.get("payload", {})
        work_id = payload.get("work_id")
        if not isinstance(file_id, str) or not isinstance(work_id, int):
            self._send(chat_id, "Не удалось определить файл или произведение. Попробуй ещё раз.")
            return
        if isinstance(file_size, int) and file_size > 20 * 1024 * 1024:
            self._send(chat_id, "Файл слишком большой. Максимальный размер — 20 МБ.")
            return
        try:
            filename, content = self.messenger.download_document(file_id)
            chapter_text = extract_document_text(filename, content)
        except (ValueError, RuntimeError) as error:
            self._send(chat_id, f"Не удалось импортировать документ: {escape(str(error))}")
            return
        title = str(payload.get("title", filename.rsplit(".", 1)[0]))
        chapter_id = self.storage.create_chapter(user_id, work_id, title, chapter_text)
        self.storage.clear_session(user_id)
        self._show_chapter(user_id, chat_id, chapter_id, note="Документ импортирован.")

    def _handle_session(
        self, user_id: int, chat_id: int, text: str, session: dict[str, Any]
    ) -> None:
        state = str(session["state"])
        payload = session.get("payload", {})
        if state == "project":
            parts = [part.strip() for part in text.split("|", 1)]
            title = parts[0][:120]
            description = parts[1] if len(parts) > 1 else ""
            if not title:
                self._send(chat_id, "Название не может быть пустым. Попробуй ещё раз или /cancel.")
                return
            project_id = self.storage.create_project(user_id, title, description)
            self.storage.clear_session(user_id)
            self._show_project(user_id, chat_id, project_id)
        elif state == "idea":
            idea_id = self.storage.create_idea(user_id, text)
            self.storage.clear_session(user_id)
            self._send(chat_id, f"💡 Идея сохранена (№{idea_id}).", main_keyboard())
        elif state == "character":
            parts = [part.strip() for part in text.split("|", 3)]
            name = parts[0]
            age = parts[1] if len(parts) > 1 else ""
            role = parts[2] if len(parts) > 2 else ""
            details = parts[3] if len(parts) > 3 else ""
            if not name:
                self._send(chat_id, "Имя персонажа не может быть пустым. Попробуй ещё раз.")
                return
            project_id = payload.get("project_id")
            character_id = self.storage.create_character(
                user_id,
                int(project_id) if isinstance(project_id, int) else None,
                name,
                age,
                role,
                details,
            )
            self.storage.clear_session(user_id)
            self._send(
                chat_id,
                f"👤 Персонаж «{escape(name)}» сохранён (№{character_id}).",
                main_keyboard(),
            )
        elif state == "task":
            due_at: str | None = None
            title = text
            if "|" in text:
                possible_date, title = (part.strip() for part in text.split("|", 1))
                try:
                    parsed = datetime.fromisoformat(possible_date)
                    if parsed.tzinfo is None:
                        parsed = parsed.astimezone()
                    due_at = parsed.isoformat(timespec="minutes")
                except ValueError:
                    self._send(
                        chat_id,
                        "Не распознал дату. Формат: ГГГГ-ММ-ДД ЧЧ:ММ | задача. Попробуй ещё раз.",
                    )
                    return
            if not title:
                self._send(chat_id, "Текст задачи не может быть пустым.")
                return
            task_id = self.storage.create_task(user_id, title, due_at)
            self.storage.clear_session(user_id)
            suffix = (
                f"\nНапомню: {due_at}" if due_at else "\nБез срока напоминание не отправляется."
            )
            self._send(chat_id, f"✅ Задача сохранена (№{task_id}).{suffix}", main_keyboard())
        elif state == "work":
            project_id = payload.get("project_id")
            if not isinstance(project_id, int):
                self.storage.clear_session(user_id)
                self._send(
                    chat_id,
                    "Не удалось определить проект. Начни заново через меню.",
                    main_keyboard(),
                )
                return
            work_id = self.storage.create_work(user_id, project_id, text[:160])
            self.storage.clear_session(user_id)
            self._show_work(user_id, chat_id, work_id)
        elif state == "chapter_title":
            work_id = payload.get("work_id")
            if not isinstance(work_id, int):
                self.storage.clear_session(user_id)
                self._send(chat_id, "Не удалось определить произведение.", main_keyboard())
                return
            self.storage.set_session(
                user_id, "chapter_content", {"work_id": work_id, "title": text[:160]}
            )
            self._send(
                chat_id,
                "Теперь отправь текст главы одним сообщением. Отправь «-», чтобы создать пустой черновик.\n\n/cancel — отмена.",
            )
        elif state == "chapter_content":
            work_id = payload.get("work_id")
            title = str(payload.get("title", "Новая глава"))
            if not isinstance(work_id, int):
                self.storage.clear_session(user_id)
                self._send(chat_id, "Не удалось определить произведение.", main_keyboard())
                return
            content = "" if text == "-" else text
            chapter_id = self.storage.create_chapter(user_id, work_id, title, content)
            self.storage.clear_session(user_id)
            self._show_chapter(user_id, chat_id, chapter_id)
        elif state == "edit_chapter":
            chapter_id = payload.get("chapter_id")
            if not isinstance(chapter_id, int):
                self.storage.clear_session(user_id)
                self._send(chat_id, "Не удалось определить главу.", main_keyboard())
                return
            self.storage.update_chapter_content(user_id, chapter_id, text)
            self.storage.clear_session(user_id)
            self._show_chapter(user_id, chat_id, chapter_id)
        elif state == "search":
            self.storage.clear_session(user_id)
            self._show_search(user_id, chat_id, text)
        elif state == "event":
            project_id = payload.get("project_id")
            if not isinstance(project_id, int):
                self.storage.clear_session(user_id)
                self._send(chat_id, "Не удалось определить проект.", main_keyboard())
                return
            event_date = ""
            title = text
            if "|" in text:
                event_date, title = (part.strip() for part in text.split("|", 1))
            event_id = self.storage.create_event(user_id, project_id, title, event_date)
            self.storage.clear_session(user_id)
            self._show_events(user_id, chat_id, project_id, f"Событие сохранено (№{event_id}).")
        else:
            self.storage.clear_session(user_id)
            self._send(chat_id, "Состояние ввода сброшено. Попробуй ещё раз.", main_keyboard())

    def _handle_callback(self, callback: dict[str, Any]) -> None:
        callback_id = callback.get("id")
        sender = callback.get("from")
        message = callback.get("message")
        data = callback.get("data")
        if not isinstance(callback_id, str):
            return
        self.messenger.answer_callback_query(callback_id)
        if (
            not isinstance(sender, dict)
            or not isinstance(message, dict)
            or not isinstance(data, str)
        ):
            return
        user_id = sender.get("id")
        chat = message.get("chat")
        message_id = message.get("message_id")
        if (
            not isinstance(user_id, int)
            or not isinstance(chat, dict)
            or not isinstance(chat.get("id"), int)
            or not isinstance(message_id, int)
        ):
            return
        chat_id = int(chat["id"])
        self.storage.ensure_user(user_id, chat_id)
        if data == "m:home":
            self.storage.clear_session(user_id)
        self._route_callback(user_id, chat_id, message_id, data)

    def _route_callback(self, user_id: int, chat_id: int, message_id: int, data: str) -> None:
        parts = data.split(":")
        action = parts[0]
        value = parts[1] if len(parts) > 1 else ""
        if data == "m:home":
            self._show(
                user_id,
                chat_id,
                message_id,
                "✍️ <b>ЛитКабинет</b>\nТвоё пространство для литературных проектов.",
                main_keyboard(),
            )
        elif data == "m:help":
            self._show(
                user_id, chat_id, message_id, self._help_text(), keyboard([("⬅️ В меню", "m:home")])
            )
        elif data == "m:projects":
            self._show_projects(user_id, chat_id, message_id)
        elif data == "m:ideas":
            self._show_ideas(user_id, chat_id, message_id)
        elif data == "m:characters":
            self._show_characters(user_id, chat_id, message_id)
        elif data == "m:tasks":
            self._show_tasks(user_id, chat_id, message_id)
        elif data == "m:stats":
            self._show_stats(user_id, chat_id, message_id)
        elif data == "m:backup":
            self.messenger.send_document(
                chat_id,
                "litcabinet-backup.sqlite3",
                self.storage.backup_bytes(),
                "Резервная копия базы ЛитКабинета",
            )
            self._show(
                user_id,
                chat_id,
                message_id,
                "💾 Резервная копия базы отправлена.",
                keyboard([("⬅️ В меню", "m:home")]),
            )
        elif action == "p" and value.isdigit():
            self._show_project(user_id, chat_id, int(value), message_id)
        elif action == "pc" and value.isdigit():
            self._show_project_characters(user_id, chat_id, int(value), message_id)
        elif action == "w" and value.isdigit():
            self._show_works(user_id, chat_id, int(value), message_id)
        elif action == "wk" and value.isdigit():
            self._show_work(user_id, chat_id, int(value), message_id)
        elif action == "ch" and value.isdigit():
            self._show_chapter(user_id, chat_id, int(value), message_id)
        elif action == "idea" and value.isdigit():
            idea = self.storage.get_idea(user_id, int(value))
            if idea:
                body = escape(str(idea["body"]))
                self._show(
                    user_id,
                    chat_id,
                    message_id,
                    f"💡 <b>Идея №{value}</b>\n\n{body}",
                    keyboard([("⬅️ К идеям", "m:ideas")]),
                )
        elif action == "char" and value.isdigit():
            character = self.storage.get_character(user_id, int(value))
            if character:
                text = (
                    f"👤 <b>{escape(str(character['name']))}</b>\n"
                    f"Возраст: {escape(str(character['age'] or 'не указан'))}\n"
                    f"Роль: {escape(str(character['role'] or 'не указана'))}\n\n"
                    f"{escape(str(character['details']))}"
                )
                project_id = character.get("project_id")
                back_data = f"pc:{project_id}" if isinstance(project_id, int) else "m:characters"
                self._show(user_id, chat_id, message_id, text, keyboard([("⬅️ Назад", back_data)]))
        elif action == "done" and value.isdigit():
            self.storage.complete_task(user_id, int(value))
            self._show_tasks(user_id, chat_id, message_id, "Задача отмечена выполненной.")
        elif action == "archive" and value.isdigit():
            self.storage.archive_project(user_id, int(value))
            self._show_projects(user_id, chat_id, message_id, "Проект перенесён в архив.")
        elif action == "events" and value.isdigit():
            self._show_events(user_id, chat_id, int(value), message_id=message_id)
        elif action == "export" and value.isdigit():
            export = self.storage.export_project(user_id, int(value))
            if export is not None:
                self.messenger.send_document(
                    chat_id,
                    f"project-{value}.md",
                    export.encode("utf-8"),
                    "Экспорт литературного проекта",
                )
            else:
                self._show(user_id, chat_id, message_id, "Проект не найден.", main_keyboard())
        elif action == "editc" and value.isdigit():
            self.storage.set_session(user_id, "edit_chapter", {"chapter_id": int(value)})
            self._show(
                user_id,
                chat_id,
                message_id,
                "Отправь новый полный текст главы. Он сохранится как новая версия.\n\n/cancel — отмена.",
                keyboard([("Отмена", "m:home")]),
            )
        elif action == "statusc" and value.isdigit():
            status = self.storage.cycle_chapter_status(user_id, int(value))
            self._show_chapter(
                user_id,
                chat_id,
                int(value),
                message_id,
                f"Статус изменён: {status}" if status else "Глава не найдена.",
            )
        elif action == "f":
            if value == "project":
                self._start_flow(
                    user_id,
                    chat_id,
                    message_id,
                    "project",
                    "Отправь название проекта. Можно добавить описание: Название | Описание",
                )
            elif value == "idea":
                self._start_flow(
                    user_id, chat_id, message_id, "idea", "Отправь текст идеи одним сообщением."
                )
            elif value == "character":
                project_id = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
                payload = {"project_id": project_id} if project_id is not None else {}
                self.storage.set_session(user_id, "character", payload)
                self._show(
                    user_id,
                    chat_id,
                    message_id,
                    "Отправь карточку в формате:\nИмя | возраст | роль | описание\n\n/cancel — отмена.",
                    keyboard([("Отмена", "m:home")]),
                )
            elif value == "task":
                self._start_flow(
                    user_id,
                    chat_id,
                    message_id,
                    "task",
                    "Отправь задачу. Для напоминания укажи дату и время:\nГГГГ-ММ-ДД ЧЧ:ММ | Текст задачи\n\n/cancel — отмена.",
                )
            elif value == "work" and len(parts) > 2 and parts[2].isdigit():
                project_id = int(parts[2])
                self.storage.set_session(user_id, "work", {"project_id": project_id})
                self._show(
                    user_id,
                    chat_id,
                    message_id,
                    "Отправь название произведения.\n\n/cancel — отмена.",
                    keyboard([("Отмена", f"p:{project_id}")]),
                )
            elif value == "chapter" and len(parts) > 2 and parts[2].isdigit():
                work_id = int(parts[2])
                self.storage.set_session(user_id, "chapter_title", {"work_id": work_id})
                self._show(
                    user_id,
                    chat_id,
                    message_id,
                    "Отправь название главы.\n\n/cancel — отмена.",
                    keyboard([("Отмена", f"wk:{work_id}")]),
                )
            elif value == "search":
                self._start_flow(
                    user_id, chat_id, message_id, "search", "Что найти? Отправь слово или фразу."
                )
            elif value == "event" and len(parts) > 2 and parts[2].isdigit():
                project_id = int(parts[2])
                self.storage.set_session(user_id, "event", {"project_id": project_id})
                self._show(
                    user_id,
                    chat_id,
                    message_id,
                    "Отправь событие. Можно указать дату: ГГГГ-ММ-ДД | Описание события.",
                    keyboard([("Отмена", f"p:{project_id}")]),
                )

    def _start_flow(
        self, user_id: int, chat_id: int, message_id: int, state: str, prompt: str
    ) -> None:
        self.storage.set_session(user_id, state)
        self._show(user_id, chat_id, message_id, prompt, keyboard([("Отмена", "m:home")]))

    def _show(
        self,
        user_id: int,
        chat_id: int,
        message_id: int | None,
        text: str,
        markup: dict[str, Any] | None = None,
    ) -> None:
        del user_id
        if message_id is not None:
            try:
                self.messenger.edit_message_text(chat_id, message_id, text, markup)
                return
            except Exception as error:
                print(f"Не удалось обновить сообщение Telegram: {error}", flush=True)
        self._send(chat_id, text, markup)

    def _send(self, chat_id: int, text: str, markup: dict[str, Any] | None = None) -> None:
        self.messenger.send_message(chat_id, text, markup)

    def _show_home(self, chat_id: int) -> None:
        self._send(
            chat_id,
            "✍️ <b>ЛитКабинет</b>\nТвоё личное пространство для литературных проектов.\n\n"
            "Выбери раздел или просто отправь мне мысль — я сохраню её в банк идей.",
            main_keyboard(),
        )

    def _show_projects(
        self, user_id: int, chat_id: int, message_id: int | None = None, note: str = ""
    ) -> None:
        projects = self.storage.list_projects(user_id)
        rows = [
            [(f"📖 {escape(str(project['title']))[:45]}", f"p:{project['id']}")]
            for project in projects[:20]
        ]
        rows.append([("➕ Новый проект", "f:project"), ("⬅️ Меню", "m:home")])
        text = "📚 <b>Мои проекты</b>\n"
        if note:
            text += f"\n{escape(note)}\n"
        text += (
            "\nВыбери проект или создай новый."
            if projects
            else "\nПока нет проектов. Создай первый!"
        )
        self._show(user_id, chat_id, message_id, text, keyboard(*rows))

    def _show_project(
        self, user_id: int, chat_id: int, project_id: int, message_id: int | None = None
    ) -> None:
        project = self.storage.get_project(user_id, project_id)
        if project is None:
            self._show(user_id, chat_id, message_id, "Проект не найден.", main_keyboard())
            return
        text = (
            f"📖 <b>{escape(str(project['title']))}</b>\n"
            f"Статус: {escape(str(project['status']))}\n\n"
            f"{escape(str(project['description']) or 'Описание пока не добавлено.')}"
        )
        self._show(
            user_id,
            chat_id,
            message_id,
            text,
            keyboard(
                [("📄 Произведения и главы", f"w:{project_id}")],
                [("👤 Персонажи", f"pc:{project_id}"), ("🕰 Хронология", f"events:{project_id}")],
                [("📦 Экспорт Markdown", f"export:{project_id}")],
                [("🗄 В архив", f"archive:{project_id}"), ("⬅️ Проекты", "m:projects")],
            ),
        )

    def _show_works(
        self, user_id: int, chat_id: int, project_id: int, message_id: int | None = None
    ) -> None:
        project = self.storage.get_project(user_id, project_id)
        if project is None:
            self._show(user_id, chat_id, message_id, "Проект не найден.", main_keyboard())
            return
        works = self.storage.list_works(user_id, project_id)
        rows = [
            [(f"📄 {escape(str(work['title']))[:45]}", f"wk:{work['id']}")] for work in works[:20]
        ]
        rows.extend(
            [
                [("➕ Добавить произведение", f"f:work:{project_id}")],
                [("⬅️ К проекту", f"p:{project_id}")],
            ]
        )
        text = f"📄 <b>{escape(str(project['title']))}</b>\nПроизведения и сборники:"
        self._show(user_id, chat_id, message_id, text, keyboard(*rows))

    def _show_work(
        self, user_id: int, chat_id: int, work_id: int, message_id: int | None = None
    ) -> None:
        work = self.storage.get_work(user_id, work_id)
        if work is None:
            self._show(user_id, chat_id, message_id, "Произведение не найдено.", main_keyboard())
            return
        chapters = self.storage.list_chapters(user_id, work_id)
        rows = [
            [
                (
                    f"📝 {escape(str(chapter['title']))[:40]} · {chapter['status']}",
                    f"ch:{chapter['id']}",
                )
            ]
            for chapter in chapters[:20]
        ]
        rows.extend(
            [
                [("➕ Новая глава", f"f:chapter:{work_id}")],
                [("⬅️ К произведениям", f"w:{work['project_id']}")],
            ]
        )
        self._show(
            user_id,
            chat_id,
            message_id,
            f"📄 <b>{escape(str(work['title']))}</b>\nГлав: {len(chapters)}",
            keyboard(*rows),
        )

    def _show_chapter(
        self,
        user_id: int,
        chat_id: int,
        chapter_id: int,
        message_id: int | None = None,
        note: str = "",
    ) -> None:
        chapter = self.storage.get_chapter(user_id, chapter_id)
        if chapter is None:
            self._show(user_id, chat_id, message_id, "Глава не найдена.", main_keyboard())
            return
        content = str(chapter["content"])
        preview = escape(content[:2300]) + ("…" if len(content) > 2300 else "")
        text = (
            f"📝 <b>{escape(str(chapter['title']))}</b>\n"
            f"Статус: {escape(str(chapter['status']))}\n"
            f"Слов: {chapter['word_count']} · Символов: {chapter['char_count']}\n"
        )
        if note:
            text += f"\n{escape(note)}\n"
        text += f"\n{preview or 'Текст главы пока пуст.'}"
        self._show(
            user_id,
            chat_id,
            message_id,
            text,
            keyboard(
                [
                    ("✏️ Заменить текст", f"editc:{chapter_id}"),
                    ("🔄 Изменить статус", f"statusc:{chapter_id}"),
                ],
                [("⬅️ К главам", f"wk:{chapter['work_id']}")],
            ),
        )

    def _show_ideas(self, user_id: int, chat_id: int, message_id: int | None = None) -> None:
        ideas = self.storage.list_ideas(user_id)
        rows = [
            [(f"💡 {escape(str(idea['body']).replace(chr(10), ' '))[:42]}", f"idea:{idea['id']}")]
            for idea in ideas
        ]
        rows.extend([[("➕ Добавить идею", "f:idea")], [("⬅️ Меню", "m:home")]])
        text = "💡 <b>Банк идей</b>\n\n" + (
            "Выбери запись:"
            if ideas
            else "Пока пусто. Можно просто отправить боту мысль — она сохранится здесь."
        )
        self._show(user_id, chat_id, message_id, text, keyboard(*rows))

    def _show_characters(self, user_id: int, chat_id: int, message_id: int | None = None) -> None:
        characters = self.storage.list_characters(user_id)
        rows = [
            [(f"👤 {escape(str(character['name']))[:45]}", f"char:{character['id']}")]
            for character in characters[:20]
        ]
        rows.extend([[("➕ Добавить персонажа", "f:character")], [("⬅️ Меню", "m:home")]])
        text = "👤 <b>Персонажи</b>\n\n" + (
            "Выбери карточку:" if characters else "Пока нет персонажей. Создай первую карточку."
        )
        self._show(user_id, chat_id, message_id, text, keyboard(*rows))

    def _show_project_characters(
        self, user_id: int, chat_id: int, project_id: int, message_id: int | None = None
    ) -> None:
        project = self.storage.get_project(user_id, project_id)
        if project is None:
            self._show(user_id, chat_id, message_id, "Проект не найден.", main_keyboard())
            return
        characters = self.storage.list_characters(user_id, project_id)
        rows = [
            [(f"👤 {str(character['name'])[:45]}", f"char:{character['id']}")]
            for character in characters[:20]
        ]
        rows.extend(
            [
                [("➕ Добавить персонажа", f"f:character:{project_id}")],
                [("⬅️ К проекту", f"p:{project_id}")],
            ]
        )
        text = f"👤 <b>Персонажи проекта «{escape(str(project['title']))}»</b>"
        if not characters:
            text += "\n\nПока нет персонажей. Добавь первую карточку."
        self._show(user_id, chat_id, message_id, text, keyboard(*rows))

    def _show_tasks(
        self, user_id: int, chat_id: int, message_id: int | None = None, note: str = ""
    ) -> None:
        tasks = self.storage.list_tasks(user_id)
        rows = [[(f"✅ {escape(str(task['title']))[:38]}", f"done:{task['id']}")] for task in tasks]
        rows.extend([[("➕ Новая задача", "f:task")], [("⬅️ Меню", "m:home")]])
        text = "✅ <b>Мои задачи</b>\n"
        if note:
            text += f"\n{escape(note)}\n"
        text += (
            "\nНажми на задачу, чтобы отметить её выполненной."
            if tasks
            else "\nАктивных задач нет."
        )
        self._show(user_id, chat_id, message_id, text, keyboard(*rows))

    def _show_events(
        self,
        user_id: int,
        chat_id: int,
        project_id: int,
        note: str = "",
        message_id: int | None = None,
    ) -> None:
        project = self.storage.get_project(user_id, project_id)
        if project is None:
            self._show(user_id, chat_id, message_id, "Проект не найден.", main_keyboard())
            return
        events = self.storage.list_events(user_id, project_id)
        lines = [f"🕰 <b>Хронология: {escape(str(project['title']))}</b>"]
        if note:
            lines.append(escape(note))
        if events:
            lines.extend(
                [
                    "",
                    *[
                        f"• {escape(str(event['event_date']) + ' — ' if event['event_date'] else '')}{escape(str(event['title']))}"
                        for event in events
                    ],
                ]
            )
        else:
            lines.append("\nСобытий пока нет.")
        self._show(
            user_id,
            chat_id,
            message_id,
            "\n".join(lines),
            keyboard(
                [("➕ Добавить событие", f"f:event:{project_id}")],
                [("⬅️ К проекту", f"p:{project_id}")],
            ),
        )

    def _show_stats(self, user_id: int, chat_id: int, message_id: int | None = None) -> None:
        stats = self.storage.stats(user_id)
        text = (
            "📊 <b>Статистика</b>\n\n"
            f"📚 Проектов: {stats['projects']}\n"
            f"📄 Произведений: {stats['works']}\n"
            f"📝 Глав: {stats['chapters']} (готово: {stats['ready_chapters']})\n"
            f"🔤 Слов в сохранённых главах: {stats['words']}\n"
            f"💡 Идей: {stats['ideas']}\n"
            f"👤 Персонажей: {stats['characters']}\n"
            f"✅ Активных задач: {stats['open_tasks']}"
        )
        self._show(user_id, chat_id, message_id, text, keyboard([("⬅️ Меню", "m:home")]))

    def _show_search(
        self, user_id: int, chat_id: int, query: str, message_id: int | None = None
    ) -> None:
        if not query:
            self.storage.set_session(user_id, "search")
            self._show(
                user_id,
                chat_id,
                message_id,
                "Отправь фразу для поиска.",
                keyboard([("⬅️ Меню", "m:home")]),
            )
            return
        results = self.storage.search(user_id, query)
        lines = [f"🔎 <b>Результаты поиска: {escape(query[:80])}</b>"]
        if results:
            lines.extend(
                [
                    "",
                    *[
                        f"<b>{escape(item['kind'])}: {escape(item['title'][:100])}</b>\n{escape(item['detail'][:180])}"
                        for item in results
                    ],
                ]
            )
        else:
            lines.append("\nНичего не найдено.")
        self._show(
            user_id, chat_id, message_id, "\n\n".join(lines), keyboard([("⬅️ Меню", "m:home")])
        )

    def notify_due_tasks(self) -> None:
        now = datetime.now().astimezone()
        for task in self.storage.unreminded_tasks():
            due_at = task.get("due_at")
            if not isinstance(due_at, str):
                continue
            try:
                due = datetime.fromisoformat(due_at)
                if due.tzinfo is None:
                    due = due.astimezone()
            except ValueError:
                continue
            if due <= now:
                self._send(int(task["chat_id"]), f"⏰ Напоминание: {escape(str(task['title']))}")
                self.storage.mark_task_reminded(int(task["id"]))

    @staticmethod
    def _help_text() -> str:
        return (
            "❔ <b>Как пользоваться ЛитКабинетом</b>\n\n"
            "/start — главное меню\n/projects — проекты\n/ideas — банк идей\n"
            "/characters — персонажи\n/tasks — задачи\n/stats — статистика\n"
            "/search слово — поиск\n/cancel — отменить текущий ввод\n\n"
            "Можно отправить боту обычное текстовое сообщение без команды — оно сохранится как идея."
        )
