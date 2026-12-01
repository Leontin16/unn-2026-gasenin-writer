"""Tests for environment-based configuration."""

import os
import unittest
from unittest.mock import patch

from bot.config import Config


class ConfigTests(unittest.TestCase):
    def test_loads_required_values_and_defaults(self) -> None:
        with patch.dict(os.environ, {"TELEGRAM_TOKEN": "test-token"}, clear=True):
            config = Config.from_env()
        self.assertEqual(config.token, "test-token")
        self.assertEqual(config.base_url, "https://api.telegram.org")
        self.assertEqual(config.poll_timeout, 30)

    def test_rejects_missing_token(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "TELEGRAM_TOKEN"):
                Config.from_env()

    def test_rejects_timeout_outside_supported_range(self) -> None:
        with patch.dict(os.environ, {"TELEGRAM_TOKEN": "token", "POLL_TIMEOUT": "90"}, clear=True):
            with self.assertRaisesRegex(ValueError, "between 5 and 60"):
                Config.from_env()


if __name__ == "__main__":
    unittest.main()
