import unittest
from datetime import datetime, timezone

from jobbot.models import TargetCriteria, Vacancy
from jobbot.service import VacancyPublisher


def vacancy(**overrides):
    values = {
        "source": "habr",
        "external_id": "1",
        "title": "React developer",
        "company": "Acme",
        "location": "Москва",
        "remote": False,
        "salary": "",
        "experience": "",
        "description": "React TypeScript",
        "url": "https://example.test/1",
        "published_at": datetime(2026, 8, 3, 7, tzinfo=timezone.utc),
    }
    values.update(overrides)
    return Vacancy(**values)


class FakeSource:
    def __init__(self, items=None, error=None):
        self.items = items or []
        self.error = error

    def fetch(self):
        if self.error:
            raise self.error
        return list(self.items)


class FakeStore:
    def __init__(self):
        self.sent_keys = set()
        self.sent_fingerprints = set()
        self.marked = []
        self.source_count = {}

    def was_sent(self, source_key, fingerprint):
        return source_key in self.sent_keys or (fingerprint and fingerprint in self.sent_fingerprints)

    def mark_sent(self, source_key, fingerprint, source):
        self.marked.append((source_key, fingerprint, source))
        self.sent_keys.add(source_key)
        self.sent_fingerprints.add(fingerprint)
        self.source_count[source] = self.source_count.get(source, 0) + 1

    def cleanup(self):
        return None


class FakeTelegramClient:
    def __init__(self, fail=False):
        self.fail = fail
        self.messages = []

    async def send_message(self, **kwargs):
        if self.fail:
            raise RuntimeError("telegram failed")
        self.messages.append(kwargs)
        return {"ok": True}


class VacancyPublisherTests(unittest.IsolatedAsyncioTestCase):
    async def test_dry_run_returns_candidate_without_sending(self):
        publisher = VacancyPublisher(
            sources=[FakeSource([vacancy()])],
            store=FakeStore(),
            telegram_client=FakeTelegramClient(),
            channel_id="@channel",
        )

        result = await publisher.publish_once(dry_run=True)

        self.assertEqual(result.status, "dry_run")
        self.assertEqual(result.vacancy.source_key, "habr:1")

    async def test_skips_duplicates_and_picks_next_fresh_candidate(self):
        store = FakeStore()
        first = vacancy()
        store.sent_fingerprints.add(first.fingerprint)
        second = vacancy(source="trudvsem", external_id="2", company="Beta", url="https://example.test/2")
        publisher = VacancyPublisher(
            sources=[FakeSource([first, second])],
            store=store,
            telegram_client=FakeTelegramClient(),
            channel_id="@channel",
        )

        result = await publisher.publish_once()

        self.assertEqual(result.status, "sent")
        self.assertEqual(result.vacancy.source_key, "trudvsem:2")

    async def test_marks_sent_only_after_telegram_success(self):
        store = FakeStore()
        publisher = VacancyPublisher(
            sources=[FakeSource([vacancy()])],
            store=store,
            telegram_client=FakeTelegramClient(fail=True),
            channel_id="@channel",
        )

        result = await publisher.publish_once()

        self.assertEqual(result.status, "send_failed")
        self.assertEqual(store.marked, [])

    async def test_source_failure_does_not_block_other_source(self):
        publisher = VacancyPublisher(
            sources=[FakeSource(error=RuntimeError("boom")), FakeSource([vacancy(source="trudvsem", external_id="2")])],
            store=FakeStore(),
            telegram_client=FakeTelegramClient(),
            channel_id="@channel",
        )

        result = await publisher.publish_once()

        self.assertEqual(result.status, "sent")
        self.assertEqual(result.vacancy.source, "trudvsem")

    async def test_uses_configured_trade_job_criteria(self):
        publisher = VacancyPublisher(
            sources=[
                FakeSource(
                    [
                        vacancy(title="React developer", description="React", location="Москва"),
                        vacancy(
                            source="trudvsem",
                            external_id="2",
                            title="Сварщик",
                            company="Завод",
                            description="Производство",
                            location="Санкт-Петербург",
                            url="https://example.test/2",
                        ),
                    ]
                )
            ],
            store=FakeStore(),
            telegram_client=FakeTelegramClient(),
            channel_id="@channel",
            criteria=TargetCriteria(professions=("Сварщик",), city="Санкт-Петербург"),
        )

        result = await publisher.publish_once(dry_run=True)

        self.assertEqual(result.status, "dry_run")
        self.assertEqual(result.vacancy.source_key, "trudvsem:2")


if __name__ == "__main__":
    unittest.main()
