import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from jobbot.storage import SentStore


class SentStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.path = Path(self.temp_dir.name) / "sent.json"

    def test_marks_sent_and_persists(self):
        store = SentStore(self.path, now_fn=lambda: datetime(2026, 8, 3, tzinfo=timezone.utc))

        store.mark_sent("habr:1", "fp-1", "habr")

        reloaded = SentStore(self.path, now_fn=lambda: datetime(2026, 8, 3, tzinfo=timezone.utc))
        self.assertTrue(reloaded.was_sent("habr:1", "fp-1"))
        self.assertEqual(reloaded.source_count["habr"], 1)

    def test_migrates_legacy_date_map(self):
        payload = {"2026-08-02": ["old-1", "old-2"]}
        self.path.write_text(json.dumps(payload), encoding="utf-8")

        store = SentStore(self.path, now_fn=lambda: datetime(2026, 8, 3, tzinfo=timezone.utc))

        self.assertTrue(store.was_sent("old-1", None))
        self.assertTrue(store.was_sent("old-2", None))

    def test_cleanup_drops_old_records(self):
        store = SentStore(self.path, retention_days=90, now_fn=lambda: datetime(2026, 8, 3, tzinfo=timezone.utc))
        store._records = {
            "old": {"sent_at": "2026-04-01T00:00:00+00:00", "fingerprint": "fp-old", "source": "habr"},
            "fresh": {"sent_at": "2026-08-02T00:00:00+00:00", "fingerprint": "fp-fresh", "source": "hh"},
        }

        store.cleanup()

        self.assertNotIn("old", store._records)
        self.assertIn("fresh", store._records)

    def test_handles_corrupt_file(self):
        self.path.write_text("{broken", encoding="utf-8")

        store = SentStore(self.path, now_fn=lambda: datetime(2026, 8, 3, tzinfo=timezone.utc))

        self.assertFalse(store.was_sent("x", "y"))
        self.assertEqual(store.source_count, {})


if __name__ == "__main__":
    unittest.main()
