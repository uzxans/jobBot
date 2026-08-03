import unittest
from unittest.mock import AsyncMock, Mock

from jobbot.commands import AdminBotController
from jobbot.runtime_config import RuntimeConfig


class FakeConfigStore:
    def __init__(self):
        self.config = RuntimeConfig.default()
        self.saved = []

    def load(self):
        return self.config

    def save(self, config):
        self.config = config
        self.saved.append(config)


class AdminBotControllerTests(unittest.IsolatedAsyncioTestCase):
    def make_update(self, user_id=10, text=""):
        update = Mock()
        update.effective_user.id = user_id
        update.message.text = text
        update.message.reply_text = AsyncMock()
        update.effective_message = update.message
        return update

    def make_update_without_message(self, user_id=10):
        update = Mock()
        update.effective_user.id = user_id
        update.message = None
        update.effective_message = None
        return update

    async def test_rejects_non_admin(self):
        controller = AdminBotController(
            admin_user_ids=(10,),
            config_store=FakeConfigStore(),
            publisher_factory=Mock(),
            status_factory=Mock(return_value="ok"),
        )
        update = self.make_update(user_id=99)

        allowed = await controller.ensure_admin(update)

        self.assertFalse(allowed)
        update.message.reply_text.assert_called_once()
        self.assertIn("99", update.message.reply_text.call_args.args[0])

    async def test_reject_without_message_does_not_crash(self):
        controller = AdminBotController(
            admin_user_ids=(10,),
            config_store=FakeConfigStore(),
            publisher_factory=Mock(),
            status_factory=Mock(return_value="ok"),
        )

        allowed = await controller.ensure_admin(self.make_update_without_message(user_id=99))

        self.assertFalse(allowed)

    async def test_jobs_flow_saves_professions_then_city(self):
        store = FakeConfigStore()
        controller = AdminBotController(
            admin_user_ids=(10,),
            config_store=store,
            publisher_factory=Mock(),
            status_factory=Mock(return_value="ok"),
        )
        context = Mock()
        context.user_data = {}

        await controller.jobs(self.make_update(text="/jobs"), context)
        await controller.handle_text(self.make_update(text="Сварщик, Грузчик"), context)
        await controller.handle_text(self.make_update(text="Москва"), context)

        self.assertEqual(store.config.professions, ("Сварщик", "Грузчик"))
        self.assertEqual(store.config.city, "Москва")

    async def test_settings_replies_with_current_config(self):
        store = FakeConfigStore()
        controller = AdminBotController(
            admin_user_ids=(10,),
            config_store=store,
            publisher_factory=Mock(),
            status_factory=Mock(return_value="ok"),
        )
        update = self.make_update()

        await controller.settings(update, Mock())

        text = update.message.reply_text.call_args.args[0]
        self.assertIn("Сварщик", text)
        self.assertIn("Санкт-Петербург", text)


if __name__ == "__main__":
    unittest.main()
