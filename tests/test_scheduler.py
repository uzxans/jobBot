import unittest
from datetime import datetime
from unittest.mock import Mock, patch

from jobbot.scheduler import MOSCOW_TZ, build_schedule_times, is_allowed_slot
from jobbot.scheduler import configure_schedule


class SchedulerTests(unittest.TestCase):
    def test_builds_required_daily_slots(self):
        self.assertEqual(build_schedule_times(), ["10:00", "12:00", "14:00", "16:00", "18:00", "20:00"])

    def test_allows_exact_slot_time(self):
        moment = datetime(2026, 8, 3, 10, 0, tzinfo=MOSCOW_TZ)
        self.assertTrue(is_allowed_slot(moment))

    def test_rejects_non_slot_time(self):
        moment = datetime(2026, 8, 3, 21, 0, tzinfo=MOSCOW_TZ)
        self.assertFalse(is_allowed_slot(moment))

    def test_configure_schedule_does_not_pass_timezone_argument_to_schedule(self):
        fake_job = Mock()
        fake_builder = Mock()
        fake_day = Mock()
        fake_at = Mock()
        fake_builder.day = fake_day
        fake_day.at.return_value = fake_at

        with patch("jobbot.scheduler.schedule.every", return_value=fake_builder):
            configure_schedule(fake_job, ["10:00"])

        fake_day.at.assert_called_once_with("10:00")
        fake_at.do.assert_called_once_with(fake_job)


if __name__ == "__main__":
    unittest.main()
