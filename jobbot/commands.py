from __future__ import annotations

from telegram.ext import CommandHandler, MessageHandler, filters

from jobbot.runtime_config import RuntimeConfig


ASKING_PROFESSIONS = "asking_professions"
ASKING_CITY = "asking_city"


class AdminBotController:
    def __init__(self, admin_user_ids, config_store, publisher_factory, status_factory) -> None:
        self.admin_user_ids = tuple(admin_user_ids)
        self.config_store = config_store
        self.publisher_factory = publisher_factory
        self.status_factory = status_factory

    async def reply(self, update, text: str) -> None:
        message = getattr(update, "effective_message", None) or getattr(update, "message", None)
        if message is None:
            return
        await message.reply_text(text)

    async def ensure_admin(self, update) -> bool:
        user_id = getattr(update.effective_user, "id", None)
        if self.admin_user_ids and user_id in self.admin_user_ids:
            return True
        await self.reply(update, f"Нет доступа. Ваш Telegram ID: {user_id}. Добавьте его в ADMIN_USER_IDS.")
        return False

    async def start(self, update, context) -> None:
        if not await self.ensure_admin(update):
            return
        await self.reply(
            update,
            "Команды: /settings, /jobs, /preview, /send_now, /status, /reset_sent"
        )

    async def settings(self, update, context) -> None:
        if not await self.ensure_admin(update):
            return
        config = self.config_store.load()
        await self.reply(update, format_config(config))

    async def jobs(self, update, context) -> None:
        if not await self.ensure_admin(update):
            return
        context.user_data["state"] = ASKING_PROFESSIONS
        await self.reply(
            update,
            "Какие профессии ищем? Отправьте через запятую, например: Сварщик, Упаковщик, Слесарь"
        )

    async def handle_text(self, update, context) -> None:
        if not await self.ensure_admin(update):
            return
        message = getattr(update, "effective_message", None) or getattr(update, "message", None)
        if message is None:
            return
        state = context.user_data.get("state")
        if state == ASKING_PROFESSIONS:
            context.user_data["professions_line"] = message.text
            context.user_data["state"] = ASKING_CITY
            await self.reply(update, "В каком городе искать?")
            return
        if state == ASKING_CITY:
            config = RuntimeConfig.from_user_input(context.user_data.get("professions_line", ""), message.text)
            self.config_store.save(config)
            context.user_data.clear()
            await self.reply(update, "Настройки сохранены.\n\n" + format_config(config))
            return
        await self.reply(update, "Используйте /jobs для настройки профессий и города.")

    async def preview(self, update, context) -> None:
        if not await self.ensure_admin(update):
            return
        result = await self.publisher_factory().publish_once(dry_run=True)
        if result.vacancy:
            await self.reply(update, f"Нашёл: {result.vacancy.title}\n{result.vacancy.url}")
        else:
            await self.reply(update, "Подходящих вакансий сейчас не найдено.")

    async def send_now(self, update, context) -> None:
        if not await self.ensure_admin(update):
            return
        result = await self.publisher_factory().publish_once(dry_run=False)
        if result.vacancy and result.status == "sent":
            await self.reply(update, f"Отправлено в канал: {result.vacancy.title}")
        else:
            await self.reply(update, f"Не отправлено. Статус: {result.status}")

    async def status(self, update, context) -> None:
        if not await self.ensure_admin(update):
            return
        await self.reply(update, self.status_factory())

    async def reset_sent(self, update, context) -> None:
        if not await self.ensure_admin(update):
            return
        self.publisher_factory().store.clear()
        await self.reply(update, "История отправленных вакансий очищена.")

    def handlers(self):
        return [
            CommandHandler("start", self.start),
            CommandHandler("settings", self.settings),
            CommandHandler("jobs", self.jobs),
            CommandHandler("preview", self.preview),
            CommandHandler("send_now", self.send_now),
            CommandHandler("status", self.status),
            CommandHandler("reset_sent", self.reset_sent),
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_text),
        ]


def format_config(config: RuntimeConfig) -> str:
    professions = ", ".join(config.professions)
    return f"Профессии:\n{professions}\n\nГород:\n{config.city}"
