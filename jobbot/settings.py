from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import dotenv_values

from jobbot.scheduler import build_schedule_times


DEFAULT_QUERIES = (
    "React developer",
    "React разработчик",
    "Frontend React",
    "Frontend TypeScript React",
)
DEFAULT_TRUDVSEM_REGIONS = ("7700000000000", "7800000000000")
DEFAULT_HABR_QUERY = "react"
DEFAULT_HH_AREAS = (1, 2)
DEFAULT_SUPERJOB_TOWNS = (4, 14)


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str
    channel_id: str
    hh_client_id: str
    hh_client_secret: str
    hh_redirect_uri: str
    hh_access_token: str
    hh_refresh_token: str
    superjob_api_key: str
    state_file: str
    runtime_config_file: str
    admin_user_ids: tuple[int, ...]
    schedule_times: list[str]
    search_queries: tuple[str, ...]
    trudvsem_region_codes: tuple[str, ...]
    hh_area_ids: tuple[int, ...]
    superjob_town_ids: tuple[int, ...]
    habr_query: str
    timezone_name: str


def load_env_values(env_path: str | Path = ".env") -> dict[str, str]:
    values = {
        key: value
        for key, value in dotenv_values(Path(env_path)).items()
        if key and value is not None
    }
    values.update({key: value for key, value in os.environ.items() if value is not None})
    return values


def load_settings(env_path: str | Path = ".env") -> Settings:
    values = load_env_values(env_path)
    bot_token = (values.get("BOT_TOKEN") or values.get("TELEGRAM_BOT_TOKEN") or "").strip()
    channel_id = values.get("CHANNEL_ID", "").strip()
    if not bot_token:
        raise ValueError("BOT_TOKEN is required")
    if not channel_id:
        raise ValueError("CHANNEL_ID is required")

    queries = tuple(
        item.strip()
        for item in values.get("SEARCH_QUERIES", ",".join(DEFAULT_QUERIES)).split(",")
        if item.strip()
    )
    regions = tuple(
        item.strip()
        for item in values.get("TRUDVSEM_REGION_CODES", ",".join(DEFAULT_TRUDVSEM_REGIONS)).split(",")
        if item.strip()
    )
    hh_areas = tuple(
        int(item.strip()) for item in values.get("HH_AREA_IDS", "1,2").split(",") if item.strip()
    ) or DEFAULT_HH_AREAS
    superjob_towns = tuple(
        int(item.strip()) for item in values.get("SUPERJOB_TOWN_IDS", "4,14").split(",") if item.strip()
    ) or DEFAULT_SUPERJOB_TOWNS
    admin_user_ids = tuple(
        int(item.strip()) for item in values.get("ADMIN_USER_IDS", "").split(",") if item.strip()
    )

    return Settings(
        bot_token=bot_token,
        channel_id=channel_id,
        hh_client_id=values.get("HH_CLIENT_ID", "").strip(),
        hh_client_secret=values.get("HH_CLIENT_SECRET", "").strip(),
        hh_redirect_uri=values.get("HH_REDIRECT_URI", "").strip(),
        hh_access_token=values.get("HH_ACCESS_TOKEN", "").strip(),
        hh_refresh_token=values.get("HH_REFRESH_TOKEN", "").strip(),
        superjob_api_key=values.get("SUPERJOB_API_KEY", "").strip(),
        state_file=values.get("STATE_FILE", "sent_vacancies.json").strip(),
        runtime_config_file=values.get("RUNTIME_CONFIG_FILE", "bot_settings.json").strip(),
        admin_user_ids=admin_user_ids,
        schedule_times=build_schedule_times(),
        search_queries=queries,
        trudvsem_region_codes=regions,
        hh_area_ids=hh_areas,
        superjob_town_ids=superjob_towns,
        habr_query=values.get("HABR_QUERY", DEFAULT_HABR_QUERY).strip() or DEFAULT_HABR_QUERY,
        timezone_name=values.get("TIMEZONE", "Europe/Moscow").strip() or "Europe/Moscow",
    )
