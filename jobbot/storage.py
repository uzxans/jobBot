from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable


class SentStore:
    def __init__(
        self,
        path: str | Path,
        retention_days: int = 90,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.path = Path(path)
        self.retention_days = retention_days
        self.now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self._records = self._load()
        self.source_count = self._build_source_count()

    def _load(self) -> dict[str, dict[str, str]]:
        if not self.path.exists():
            return {}
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

        if self._is_legacy_payload(payload):
            return self._migrate_legacy(payload)

        if isinstance(payload, dict):
            return {
                key: value
                for key, value in payload.items()
                if isinstance(key, str) and isinstance(value, dict) and value.get("sent_at")
            }
        return {}

    def _is_legacy_payload(self, payload: object) -> bool:
        return isinstance(payload, dict) and all(isinstance(value, list) for value in payload.values())

    def _migrate_legacy(self, payload: dict[str, list[str]]) -> dict[str, dict[str, str]]:
        records: dict[str, dict[str, str]] = {}
        for day, items in payload.items():
            for source_key in items:
                records[source_key] = {
                    "sent_at": f"{day}T00:00:00+00:00",
                    "fingerprint": "",
                    "source": source_key.split(":", 1)[0] if ":" in source_key else "legacy",
                }
        return records

    def _build_source_count(self) -> dict[str, int]:
        counter = Counter(record.get("source", "unknown") for record in self._records.values())
        return dict(counter)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=self.path.parent) as handle:
            json.dump(self._records, handle, ensure_ascii=False, indent=2)
            temp_path = handle.name
        os.replace(temp_path, self.path)

    def was_sent(self, source_key: str, fingerprint: str | None) -> bool:
        if source_key in self._records:
            return True
        if fingerprint:
            return any(item.get("fingerprint") == fingerprint for item in self._records.values())
        return False

    def mark_sent(self, source_key: str, fingerprint: str, source: str) -> None:
        self._records[source_key] = {
            "sent_at": self.now_fn().astimezone(timezone.utc).isoformat(),
            "fingerprint": fingerprint,
            "source": source,
        }
        self.source_count[source] = self.source_count.get(source, 0) + 1
        self._save()

    def clear(self) -> None:
        self._records = {}
        self.source_count = {}
        self._save()

    def cleanup(self) -> None:
        threshold = self.now_fn().astimezone(timezone.utc) - timedelta(days=self.retention_days)
        cleaned: dict[str, dict[str, str]] = {}
        for key, value in self._records.items():
            try:
                sent_at = datetime.fromisoformat(value["sent_at"])
            except (KeyError, TypeError, ValueError):
                continue
            if sent_at >= threshold:
                cleaned[key] = value
        self._records = cleaned
        self.source_count = self._build_source_count()
        self._save()
