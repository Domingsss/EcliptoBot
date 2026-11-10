import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from dotenv import load_dotenv

CONFIG = Path(__file__).resolve().parent.parent / "finance_bot" / "config.py"


class ConfigTests(unittest.TestCase):
    def load_config(self, env_file):
        with patch("dotenv.load_dotenv", side_effect=lambda path, **kwargs: load_dotenv(env_file, **kwargs)):
            return runpy.run_path(str(CONFIG))

    def test_env_file_and_environment_priority(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text("TELEGRAM_TOKEN=123:test-token\nOWNER_ID=123\n")
            with patch.dict(os.environ, {}, clear=True):
                config = self.load_config(env_file)
                self.assertEqual(config["TOKEN"], "123:test-token")
                self.assertEqual(config["OWNER_ID"], 123)
                config["validate_config"]()
            with patch.dict(os.environ, {"OWNER_ID": "456"}, clear=True):
                self.assertEqual(self.load_config(env_file)["OWNER_ID"], 456)

    def test_missing_token_explains_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {}, clear=True):
                config = self.load_config(Path(directory) / "missing.env")
                with self.assertRaisesRegex(ValueError, "TELEGRAM_TOKEN.*.env"):
                    config["validate_config"]()
