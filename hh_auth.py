from __future__ import annotations

from jobbot.settings import load_env_values


def get_access_token() -> str:
    values = load_env_values()
    return values.get("HH_ACCESS_TOKEN", "").strip()
