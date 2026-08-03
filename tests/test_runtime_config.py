import tempfile
import unittest
from pathlib import Path

from jobbot.runtime_config import RuntimeConfig, RuntimeConfigStore


class RuntimeConfigTests(unittest.TestCase):
    def test_default_config_targets_trade_jobs(self):
        config = RuntimeConfig.default()

        self.assertEqual(config.professions, ("Сварщик", "Упаковщик", "Слесарь", "моляр по дереву", "Грузчик"))
        self.assertEqual(config.city, "Санкт-Петербург")

    def test_saves_and_reloads_admin_config(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "runtime.json"
            store = RuntimeConfigStore(path)

            store.save(RuntimeConfig(professions=("Сварщик", "Грузчик"), city="Москва"))

            reloaded = RuntimeConfigStore(path).load()
            self.assertEqual(reloaded.professions, ("Сварщик", "Грузчик"))
            self.assertEqual(reloaded.city, "Москва")

    def test_parses_profession_line(self):
        config = RuntimeConfig.from_user_input("Сварщик, Упаковщик,  Грузчик", "Москва")

        self.assertEqual(config.professions, ("Сварщик", "Упаковщик", "Грузчик"))
        self.assertEqual(config.city, "Москва")


if __name__ == "__main__":
    unittest.main()
