"""Application entry point."""

from bot.config import Config
from bot.dispatcher import Dispatcher
from bot.long_polling import run
from bot.sqlite_storage import SQLiteStorage
from bot.telegram_messenger import TelegramMessenger


def main() -> None:
    config = Config.from_env()
    messenger = TelegramMessenger(config.token, config.base_url)
    storage = SQLiteStorage(config.sqlite_path)
    dispatcher = Dispatcher(messenger, storage)
    run(messenger, dispatcher, config.poll_timeout)


if __name__ == "__main__":
    main()
