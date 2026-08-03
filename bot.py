from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import threading
import time

import schedule
from telegram import Bot
from telegram.ext import Application
from telegram.error import Conflict

from jobbot.commands import AdminBotController
from jobbot.http import build_http_session
from jobbot.models import TargetCriteria
from jobbot.runtime_config import RuntimeConfigStore
from jobbot.service import VacancyPublisher
from jobbot.settings import load_settings
from jobbot.sources import HHSource, HabrSource, SuperJobSource, TrudvsemSource
from jobbot.storage import SentStore
from jobbot.scheduler import configure_schedule


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("jobbot")


def build_runtime_config_store(settings=None):
    settings = settings or load_settings()
    return RuntimeConfigStore(settings.runtime_config_file)


def build_publisher():
    settings = load_settings()
    runtime_config = build_runtime_config_store(settings).load()
    session = build_http_session()
    store = SentStore(settings.state_file)
    bot = Bot(token=settings.bot_token)
    sources = [
        HabrSource(session, query=runtime_config.professions[0] if runtime_config.professions else settings.habr_query),
        TrudvsemSource(session, region_codes=settings.trudvsem_region_codes),
    ]
    if settings.hh_access_token or (settings.hh_client_id and settings.hh_client_secret):
        sources.append(
            HHSource(
                session,
                queries=runtime_config.professions,
                area_ids=settings.hh_area_ids,
                access_token=settings.hh_access_token,
            )
        )
    if settings.superjob_api_key:
        sources.append(
            SuperJobSource(
                session,
                queries=runtime_config.professions,
                api_key=settings.superjob_api_key,
                town_ids=settings.superjob_town_ids,
            )
        )
    return VacancyPublisher(
        sources=sources,
        store=store,
        telegram_client=bot,
        channel_id=settings.channel_id,
        criteria=TargetCriteria(professions=runtime_config.professions, city=runtime_config.city),
    )


async def run_publication_cycle(dry_run: bool = False) -> int:
    publisher = build_publisher()
    result = await publisher.publish_once(dry_run=dry_run)
    if result.vacancy:
        logger.info("cycle=%s vacancy=%s examined=%s", result.status, result.vacancy.source_key, result.examined)
    else:
        logger.info("cycle=%s examined=%s", result.status, result.examined)
    return 0 if result.status in {"sent", "dry_run", "no_vacancies"} else 1


def run_async_job(dry_run: bool = False) -> None:
    asyncio.run(run_publication_cycle(dry_run=dry_run))


def build_status_text() -> str:
    settings = load_settings()
    config = build_runtime_config_store(settings).load()
    enabled_sources = ["Habr", "Работа России"]
    if settings.hh_access_token or (settings.hh_client_id and settings.hh_client_secret):
        enabled_sources.append("HH")
    if settings.superjob_api_key:
        enabled_sources.append("SuperJob")
    return (
        f"Профессии: {', '.join(config.professions)}\n"
        f"Город: {config.city}\n"
        f"Источники: {', '.join(enabled_sources)}\n"
        "Расписание: 10:00, 12:00, 14:00, 16:00, 18:00, 20:00"
    )


def run_scheduler_loop(dry_run: bool = False) -> None:
    configure_schedule(lambda: run_async_job(dry_run=dry_run))
    logger.info("scheduler ready: daily at 10:00, 12:00, 14:00, 16:00, 18:00, 20:00 Europe/Moscow")
    while True:
        schedule.run_pending()
        time.sleep(15)


def build_application():
    settings = load_settings()
    application = Application.builder().token(settings.bot_token).build()
    controller = AdminBotController(
        admin_user_ids=settings.admin_user_ids,
        config_store=build_runtime_config_store(settings),
        publisher_factory=build_publisher,
        status_factory=build_status_text,
    )
    for handler in controller.handlers():
        application.add_handler(handler)
    return application


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Post fresh vacancies to Telegram by admin-configurable schedule.")
    parser.add_argument("--run-once", action="store_true", help="Run one publication cycle and exit.")
    parser.add_argument("--dry-run", action="store_true", help="Build a candidate but do not send to Telegram.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.run_once:
        return asyncio.run(run_publication_cycle(dry_run=args.dry_run))

    scheduler_thread = threading.Thread(target=run_scheduler_loop, kwargs={"dry_run": args.dry_run}, daemon=True)
    scheduler_thread.start()
    try:
        build_application().run_polling()
    except Conflict as exc:
        logger.error("Telegram polling conflict: stop other running bot processes first. %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
