from __future__ import annotations

from jobbot.settings import load_settings


_settings = load_settings()

TOKEN = _settings.bot_token
CHANNEL_ID = _settings.channel_id
CHECK_INTERVAL = 120
MAX_VACANCIES = 1
SEARCH_QUERIES = list(_settings.search_queries)
CITIES = [1, 2]
MIN_SALARY = 0
