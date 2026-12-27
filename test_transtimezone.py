# SPDX-FileCopyrightText: 2026 transtimezone contributors
#
# SPDX-License-Identifier: Apache-2.0

from datetime import datetime
from unittest import TestCase

from pytz import UTC

from transtimezone import DateExtractor, parseTimezone


class BritishSummerTimeTests(TestCase):
    def test_bst_to_utc(self):
        source = DateExtractor(
            "2023-10-25 10:00", "%Y-%m-%d %H:%M", parseTimezone("BST")
        )
        self.assertEqual(
            source.pass_dataobject(), datetime(2023, 10, 25, 9, tzinfo=UTC)
        )

    def test_lowercase_alias_uses_london_winter_time(self):
        london = parseTimezone("bst")
        self.assertEqual(london.zone, "Europe/London")
        winter = london.localize(datetime(2023, 12, 1, 10))
        self.assertEqual(winter.tzname(), "GMT")
