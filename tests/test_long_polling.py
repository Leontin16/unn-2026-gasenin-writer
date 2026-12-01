"""Tests for long polling."""

import unittest
from typing import Any
from unittest.mock import Mock

from bot.long_polling import poll_once
from tests.helpers import FakeMessenger


class LongPollingTests(unittest.TestCase):
    def test_poll_passes_required_parameters_and_keeps_empty_offset(self) -> None:
        messenger = FakeMessenger()
        dispatcher: Any = Mock()
        self.assertEqual(poll_once(messenger, dispatcher, 0), 0)
        self.assertEqual(messenger.get_updates_calls[0]["offset"], 0)
        self.assertEqual(messenger.get_updates_calls[0]["limit"], 100)
        self.assertEqual(
            messenger.get_updates_calls[0]["allowed_updates"], ["message", "callback_query"]
        )

    def test_poll_advances_offset_after_processing(self) -> None:
        messenger = FakeMessenger()
        messenger.updates = [{"update_id": 15}, {"update_id": 20}]
        dispatcher: Any = Mock()
        self.assertEqual(poll_once(messenger, dispatcher, 0), 21)
        self.assertEqual(dispatcher.handle_update.call_count, 2)

    def test_poll_does_not_decrease_offset(self) -> None:
        messenger = FakeMessenger()
        messenger.updates = [{"update_id": 3}]
        self.assertEqual(poll_once(messenger, Mock(), 10), 10)


if __name__ == "__main__":
    unittest.main()
