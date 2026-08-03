from __future__ import annotations

from datetime import datetime

from jobbot.storage import SentStore


class Database:
    def __init__(self, filename: str = "sent_vacancies.json"):
        self.store = SentStore(filename)

    def add_sent(self, vacancy_id, date=None):
        self.store.mark_sent(str(vacancy_id), "", "legacy")

    def is_sent(self, vacancy_id, date=None):
        return self.store.was_sent(str(vacancy_id), None)

    def cleanup(self, days=7):
        self.store.retention_days = days
        self.store.cleanup()
