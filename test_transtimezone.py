# SPDX-FileCopyrightText: 2026 transtimezone contributors
# SPDX-License-Identifier: Apache-2.0

import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from unittest.mock import patch

from pytz import UTC

import transtimezone as app


class FixedClock(datetime):
    instant = datetime(2026, 1, 1, 2, 0, tzinfo=UTC)

    @classmethod
    def now(cls, tz=None):
        # The host is already in January, but California is still in December.
        instant = cls.instant
        return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)


class TimeOnlyTests(unittest.TestCase):
    def convert(self, *argv, local_zone="America/Los_Angeles"):
        output = io.StringIO()
        with patch("sys.argv", ["transtimezone.py", *argv]), \
                patch.object(app, "detect_local_timezone", return_value=local_zone), \
                patch.object(app, "datetime", FixedClock), redirect_stdout(output):
            result = app.find_from_date(app.input_parser())
        return result, output.getvalue()

    def test_time_without_date_uses_today_in_local_zone(self):
        result, output = self.convert("09:15")
        self.assertEqual(result, datetime(2025, 12, 31, 17, 15, tzinfo=UTC))
        self.assertIn("Warning", output)
        self.assertIn("2025-12-31", output)
        self.assertIn("America/Los_Angeles", output)

    def test_time_in_timezone_slot_without_date(self):
        result, output = self.convert("-t", "09:15")
        self.assertEqual(result, datetime(2025, 12, 31, 17, 15, tzinfo=UTC))
        self.assertIn("2025-12-31", output)

    def test_explicit_timezone_selects_the_calendar_day(self):
        result, output = self.convert("09:15", "-t", "America/Los_Angeles", local_zone="UTC")
        self.assertEqual(result, datetime(2025, 12, 31, 17, 15, tzinfo=UTC))
        self.assertIn("2025-12-31", output)
        result, output = self.convert("09:15", "-t", "Asia/Tokyo")
        self.assertEqual(result, datetime(2026, 1, 1, 0, 15, tzinfo=UTC))
        self.assertIn("2026-01-01", output)

    def test_midnight_noon_and_afternoon(self):
        for value, hour in [("12am", 0), ("12 PM", 12), ("3pm", 15), ("1515", 15)]:
            with self.subTest(value=value):
                result, _ = self.convert(value, "-t", "UTC")
                minute = 15 if value == "1515" else 0
                self.assertEqual(result, datetime(2026, 1, 1, hour, minute, tzinfo=UTC))

    def test_invalid_clock_time(self):
        for value in ("24:00", "04:60", "13pm"):
            with self.subTest(value=value), self.assertRaises(SystemExit):
                self.convert(value)

    def test_requested_hour_uses_its_own_dst_offset(self):
        # Before the spring clock change in New York, noon is already in EDT.
        with patch.object(FixedClock, "instant", datetime(2025, 3, 9, 6, tzinfo=UTC)):
            result, _ = self.convert("12:00", "-t", "America/New_York")
        self.assertEqual(result, datetime(2025, 3, 9, 16, tzinfo=UTC))

    def test_explicit_date_does_not_warn(self):
        result, output = self.convert("2025-03-10", "14:00", "-t", "UTC")
        self.assertEqual(result, datetime(2025, 3, 10, 14, tzinfo=UTC))
        self.assertNotIn("Warning", output)


if __name__ == "__main__":
    unittest.main()
