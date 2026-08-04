import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jobbot.settings import Settings, load_settings


class SettingsTests(unittest.TestCase):
    def test_loads_required_env(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "\n".join(
                    [
                        "BOT_TOKEN=test-token",
                        "CHANNEL_ID=@jobs",
                        "HH_CLIENT_ID=client",
                        "HH_CLIENT_SECRET=secret",
                        "HH_REDIRECT_URI=https://example.test/callback",
                        "ADMIN_USER_IDS=10,20",
                        "RUNTIME_CONFIG_FILE=custom_settings.json",
                    ]
                ),
                encoding="utf-8",
            )

            settings = load_settings(env_path)

        self.assertIsInstance(settings, Settings)
        self.assertEqual(settings.channel_id, "@jobs")
        self.assertEqual(settings.admin_user_ids, (10, 20))
        self.assertEqual(settings.runtime_config_file, "custom_settings.json")
        self.assertEqual(settings.schedule_times, ["10:00", "12:00", "14:00", "16:00", "18:00", "20:00"])

    def test_requires_bot_token(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("CHANNEL_ID=@jobs\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "BOT_TOKEN"):
                load_settings(env_path)

    def test_loads_values_from_process_environment(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("", encoding="utf-8")

            with patch.dict(
                "os.environ",
                {"BOT_TOKEN": "from-env", "CHANNEL_ID": "@jobs", "ADMIN_USER_IDS": "30"},
                clear=False,
            ):
                settings = load_settings(env_path)

        self.assertEqual(settings.bot_token, "from-env")
        self.assertEqual(settings.channel_id, "@jobs")
        self.assertEqual(settings.admin_user_ids, (30,))

    def test_accepts_telegram_bot_token_alias(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text("CHANNEL_ID=@jobs\n", encoding="utf-8")

            with patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "alias-token"}, clear=False):
                settings = load_settings(env_path)

        self.assertEqual(settings.bot_token, "alias-token")


if __name__ == "__main__":
    unittest.main()
