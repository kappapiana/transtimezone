# SPDX-FileCopyrightText: 2026 KnightRefused
# SPDX-License-Identifier: Apache-2.0

import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

import transtimezone as app


class TimeOnlyTests(unittest.TestCase):
    def convert(self, *args, instant=None):
        # Tokyo is already on January 1 at this instant.
        instant = instant or datetime(2025, 12, 31, 16, 45, tzinfo=timezone.utc)
        output = io.StringIO()
        with patch("sys.argv", ["transtimezone.py", *args]), \
                patch.object(app, "datetime", wraps=datetime) as clock, \
                redirect_stdout(output):
            clock.now.side_effect = lambda tz=None: (
                instant.astimezone(tz) if tz else datetime(2025, 12, 31, 16, 45)
            )
            result = app.find_from_date(app.input_parser())
        return result, output.getvalue()

    def test_local_time_with_or_without_flag(self):
        expected = datetime(2025, 12, 31, 9, 30).astimezone(timezone.utc)
        for args in [("09:30",), ("-t", "09:30")]:
            with self.subTest(args=args):
                result, output = self.convert(*args)
                self.assertEqual(result, expected)
                self.assertIn("Warning", output)
                self.assertIn("2025-12-31", output)

    def test_today_in_source_timezone(self):
        result, output = self.convert("09:30", "-t", "Asia/Tokyo")
        self.assertEqual(result, datetime(2026, 1, 1, 0, 30, tzinfo=timezone.utc))
        self.assertIn("2026-01-01", output)

    def test_twelve_hour_clock(self):
        for text, hour in [("3pm", 15), ("12am", 0), ("12 PM", 12)]:
            with self.subTest(text=text):
                result, _ = self.convert(text, "-t", "UTC")
                self.assertEqual(result.hour, hour)

    def test_offset_at_requested_time_on_spring_forward_day(self):
        # New York switches from EST to EDT between 01:00 and 09:00.
        instant = datetime(2025, 3, 9, 6, tzinfo=timezone.utc)
        result, _ = self.convert("09:00", "-t", "America/New_York", instant=instant)
        self.assertEqual(result, datetime(2025, 3, 9, 13, tzinfo=timezone.utc))

    def test_invalid_times_do_not_silently_use_now(self):
        for text in ["24:00", "09:60", "13pm"]:
            with self.subTest(text=text), self.assertRaisesRegex(SystemExit, "Invalid time"):
                self.convert(text)

    def test_explicit_date_is_preserved(self):
        result, output = self.convert("2023-10-28", "09:30", "-t", "UTC")
        self.assertEqual(result, datetime(2023, 10, 28, 9, 30, tzinfo=timezone.utc))
        self.assertNotIn("2025-12-31", output)
