"""Long-polling loop for Telegram updates."""

import time

from bot.dispatcher import Dispatcher
from bot.messenger import Messenger


def poll_once(messenger: Messenger, dispatcher: Dispatcher, offset: int) -> int:
    updates = messenger.get_updates(
        offset=offset,
        timeout=30,
        limit=100,
        allowed_updates=("message", "callback_query"),
    )
    next_offset = offset
    for update in updates:
        dispatcher.handle_update(update)
        update_id = update.get("update_id")
        if isinstance(update_id, int):
            next_offset = max(next_offset, update_id + 1)
    return next_offset


def run(messenger: Messenger, dispatcher: Dispatcher, timeout: int = 30) -> None:
    print("ЛитКабинет запущен. Для остановки нажми Ctrl+C.", flush=True)
    offset = 0
    while True:
        try:
            updates = messenger.get_updates(
                offset=offset,
                timeout=timeout,
                limit=100,
                allowed_updates=("message", "callback_query"),
            )
            for update in updates:
                dispatcher.handle_update(update)
                update_id = update.get("update_id")
                if isinstance(update_id, int):
                    offset = max(offset, update_id + 1)
            dispatcher.notify_due_tasks()
        except KeyboardInterrupt:
            print("\nЛитКабинет остановлен.", flush=True)
            return
        except Exception as error:
            print(f"Ошибка цикла: {error}", flush=True)
            time.sleep(2)
