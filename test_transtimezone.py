# SPDX-FileCopyrightText: Carlo Piana
#
# SPDX-License-Identifier: Apache-2.0

import io
import os
import time as clock
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, time
from unittest.mock import patch

from pytz import UTC

import transtimezone as app

WINTER = datetime(2026, 1, 15, 10)
SUMMER = datetime(2026, 7, 15, 10)


class FixedClock(datetime):
    """It is 31 December in Europe, already 1 January in Tokyo."""
    @classmethod
    def now(cls, tz=None):
        instant = datetime(2025, 12, 31, 16, 45, tzinfo=UTC)
        return instant.astimezone(tz) if tz else instant.astimezone().replace(tzinfo=None)


class Base(unittest.TestCase):
    def setUp(self):
        old = os.environ.get("TZ")

        def restore():
            os.environ.pop("TZ", None)
            if old is not None:
                os.environ["TZ"] = old
            clock.tzset()
        self.addCleanup(restore)
        os.environ["TZ"] = "Europe/Rome"
        clock.tzset()

    def quiet(self, function, *args):
        self.output = io.StringIO()
        with redirect_stdout(self.output):
            return function(*args)

    def convert(self, *argv):
        with patch.object(app, "datetime", FixedClock):
            return self.quiet(lambda: app.find_from_date(app.input_parser(argv)))


class ParseTests(Base):
    def test_times(self):
        for text, expected in {"15:00": time(15), "1500": time(15), "9": time(9),
                               "3pm": time(15), "3:30 PM": time(15, 30),
                               "12am": time(0), "12pm": time(12)}.items():
            with self.subTest(text):
                self.assertEqual(app.parse_when(text), (None, expected))

    def test_dates_with_time(self):
        for text in ("2023-10-28 15:00", "2023-10-28T15:00", "2023-10-28 15:00:00",
                     "2023-10-28 3pm", "2023-10-28 3 pm", "Oct 28, 2023 at 3pm",
                     "October 28, 2023 3:00pm", "28 Oct 2023 3pm",
                     "28/10/2023 15:00", "10/28/2023 15:00"):
            with self.subTest(text):
                self.assertEqual(app.parse_when(text), (date(2023, 10, 28), time(15)))

    def test_date_only_is_midnight(self):
        for text in ("2023-10-28", "28 Oct 2023", "Oct 28, 2023"):
            with self.subTest(text):
                self.assertEqual(app.parse_when(text), (date(2023, 10, 28), time(0)))

    def test_ambiguous_date(self):
        with self.assertRaisesRegex(ValueError, "2026-05-06 or 2026-06-05"):
            app.parse_when("05/06/2026 10:00")
        self.assertEqual(app.parse_when("05/05/2026")[0], date(2026, 5, 5))

    def test_invalid(self):
        for text in ("25:00", "09:60", "13pm", "0am", "2023-13-45", "2023-10-28 25:00",
                     "hello"):
            with self.subTest(text), self.assertRaises(ValueError):
                app.parse_when(text)


class ZoneTests(Base):
    def find(self, text, when=SUMMER):
        return str(self.quiet(app.find_zone, text, when))

    def test_names_cities_and_nicknames(self):
        for text, expected in {"Asia/Tokyo": "Asia/Tokyo", "CET": "CET",
                               "new york": "America/New_York", "york": "America/New_York",
                               "London": "Europe/London", "hong kong": "Asia/Hong_Kong",
                               "nyc": "America/New_York", "LA": "America/Los_Angeles",
                               "hk": "Asia/Hong_Kong"}.items():
            with self.subTest(text):
                self.assertEqual(self.find(text), expected)

    def test_abbreviation(self):
        for text, expected in {"BST": "Europe/London", "bst": "Europe/London",
                               "JST": "Asia/Tokyo", "EDT": "America/New_York",
                               "CEST": "CET", "ChST": "Pacific/Guam",
                               "chst": "Pacific/Guam"}.items():
            with self.subTest(text):
                self.assertEqual(self.find(text), expected)
                self.assertNotIn("Warning", self.output.getvalue())

    def test_unknown_abbreviation_is_not_part_of_a_place(self):
        # PET is in Petersburg, ART in Khartoum, Z in Zagreb
        for text in ("PET", "pet", "ART", "Z"):
            with self.subTest(text), self.assertRaisesRegex(ValueError, "Unknown timezone"):
                self.find(text)
        for text, expected in {"Rome": "Europe/Rome", "york": "America/New_York",
                               "petersb": "America/Indiana/Petersburg"}.items():
            with self.subTest(text):
                self.assertEqual(self.find(text), expected)

    def test_short_word_still_asks(self):
        with patch("builtins.input", return_value="1"):
            self.assertEqual(self.find("chi"), "America/Chicago")
        self.assertIn("Asia/Ho_Chi_Minh", self.output.getvalue())

    def test_abbreviation_out_of_season_warns(self):
        self.assertEqual(self.find("BST", WINTER), "Europe/London")
        self.assertIn("not on BST on 2026-01-15, using GMT", self.output.getvalue())

    def test_ambiguous_abbreviation_asks(self):
        with patch("builtins.input", side_effect=["0", "x", "1"]):
            self.find("IST")
        for place in ("Asia/Kolkata", "Europe/Dublin", "Asia/Jerusalem"):
            self.assertIn(place, self.output.getvalue())

    def test_pst_in_summer_is_not_silently_manila(self):
        with patch("builtins.input", return_value="1"):
            self.assertEqual(self.find("PST"), "America/Los_Angeles")
        self.assertIn("Asia/Manila", self.output.getvalue())

    def test_no_answer_and_unknown(self):
        with patch("builtins.input", side_effect=EOFError), self.assertRaises(ValueError):
            self.find("IST")
        for text in ("bogus", "", "america"):
            with self.subTest(text), self.assertRaises(ValueError):
                self.find(text)


class ConvertTests(Base):
    def test_with_timezone(self):
        self.assertEqual(self.convert("2023-10-25", "10:00", "-t", "BST"),
                         datetime(2023, 10, 25, 9, tzinfo=UTC))
        self.assertNotIn("Warning", self.output.getvalue())

    def test_date_without_timezone_is_local(self):
        self.assertEqual(self.convert("2026-07-01", "10:00"),
                         datetime(2026, 7, 1, 8, tzinfo=UTC))

    def test_unquoted_words(self):
        self.assertEqual(self.convert("Oct", "28,", "2023", "at", "3", "pm", "-t", "UTC"),
                         datetime(2023, 10, 28, 15, tzinfo=UTC))

    def test_time_only_is_today_in_local_time(self):
        for argv in (["09:30"], ["-t", "09:30"], ["-t", "9:30am"]):
            with self.subTest(argv):
                self.assertEqual(self.convert(*argv), datetime(2025, 12, 31, 8, 30, tzinfo=UTC))
                self.assertIn("2025-12-31 (today in Europe/Rome, local time)",
                              self.output.getvalue())

    def test_local_zone_name(self):
        with patch.dict(os.environ), \
                patch("os.readlink", return_value="/usr/share/zoneinfo/Asia/Tokyo") as link:
            os.environ["TZ"] = "CET-1CEST"  # valid for the system, but has no name
            self.assertEqual(app.local_zone_name(), "local time")
            del os.environ["TZ"]
            self.assertEqual(app.local_zone_name(), "Asia/Tokyo, local time")
            link.side_effect = OSError
            self.assertEqual(app.local_zone_name(), "local time")

    def test_time_only_is_today_in_source_timezone(self):
        self.assertEqual(self.convert("3pm", "-t", "Asia/Tokyo"),
                         datetime(2026, 1, 1, 6, tzinfo=UTC))

    def test_nothing_is_now(self):
        self.assertEqual(self.convert(), datetime(2025, 12, 31, 16, 45, tzinfo=UTC))


if __name__ == "__main__":
    unittest.main()
