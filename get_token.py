from __future__ import annotations

import argparse
import json
from pathlib import Path

import requests

from jobbot.http import build_http_session
from jobbot.settings import load_env_values


TOKEN_URL = "https://api.hh.ru/token"


def exchange_token(code: str) -> dict:
    values = load_env_values()
    client_id = values.get("HH_CLIENT_ID", "").strip()
    client_secret = values.get("HH_CLIENT_SECRET", "").strip()
    redirect_uri = values.get("HH_REDIRECT_URI", "").strip()
    if not client_id or not client_secret or not redirect_uri:
        raise ValueError("HH_CLIENT_ID, HH_CLIENT_SECRET and HH_REDIRECT_URI are required in .env")

    session = build_http_session()
    response = session.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "code": code,
        },
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description="Exchange HH authorization code for tokens.")
    parser.add_argument("--code", required=True, help="Authorization code returned by HH callback")
    args = parser.parse_args()

    payload = exchange_token(args.code)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
