#!/usr/bin/env python3

# SPDX-FileCopyrightText: Carlo Piana
#
# SPDX-License-Identifier: Apache-2.0

"""Translate a date and time between timezones."""

import argparse
import os
import re
from datetime import datetime

from pytz import UTC, UnknownTimeZoneError, common_timezones, timezone

script_dir = os.path.abspath(os.path.dirname(__file__))
timezone_file = os.path.join(script_dir, "listzones.asc")

# The timezones always shown; more can be added in listzones.asc
DEFAULT_ZONES = {"CET": "Central European Time",
                 "America/New_York": "New York Time",
                 "America/Los_Angeles": "Los Angeles Time",
                 "Australia/Sydney": "Sydney Time",
                 "Asia/Tokyo": "Tokyo (Japan) Time",
                 "Europe/London": "London time, (GMT or BST)"}

# Nicknames only: city names and abbreviations such as BST or JST come from
# the timezone database and need no entry here.
NICKNAMES = {"nyc": "America/New_York",
             "ny": "America/New_York",
             "la": "America/Los_Angeles",
             "sf": "America/Los_Angeles",
             "california": "America/Los_Angeles",
             "pacific time": "America/Los_Angeles",
             "hk": "Asia/Hong_Kong"}

# Commas are removed before these are tried
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d",
                "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y")

TIME = r"\d{1,2}(?::?\d{2}(?::\d{2})?)?\s*(?:[aApP][mM])?"


def load_zones(path=timezone_file):
    """Return the timezones to show, including those in the config file."""
    zones = dict(DEFAULT_ZONES)
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f.read().splitlines():
                if line.strip() and not line.startswith("#"):
                    name, comment = line.split(":", 1)
                    zones[name] = comment
    return zones


# --- Dates and times ---------------------------------------------------------

def parse_time(text):
    """Parse 15:00, 1500, 3pm or 3:30 PM; None if it is not a valid time."""
    match = re.fullmatch(
        r"(\d{1,2})(?::?(\d{2})(?::(\d{2}))?)?\s*(am|pm)?", text.strip(), re.I)
    if not match:
        return None
    hour, minute, second = (int(part or 0) for part in match.groups()[:3])
    period = (match.group(4) or "").lower()
    if period:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if period == "pm" else 0)
    try:
        return datetime.min.replace(hour=hour, minute=minute, second=second).time()
    except ValueError:
        return None


def parse_date(text):
    """Parse a date; None if it is not one.

    Raises ValueError for dates like 05/06/2026, which mean different days in
    Europe and in the US.
    """
    text = " ".join(text.replace(",", " ").split())

    def attempt(formats):
        found = set()
        for fmt in formats:
            try:
                found.add(datetime.strptime(text, fmt).date())
            except ValueError:
                pass
        return sorted(found)

    slashed = attempt(("%d/%m/%Y", "%m/%d/%Y"))
    if len(slashed) > 1:
        raise ValueError(f"'{text}' could be {slashed[0]} or {slashed[1]}: "
                         "please write it as YYYY-MM-DD")
    return next(iter(slashed or attempt(DATE_FORMATS)), None)


def parse_when(text):
    """Split the input into (date, time). The date is None if not given."""
    text = text.strip()
    # The date goes first, or the year in "28 Oct 2023" would pass for 20:23
    date = parse_date(text)
    if date:
        return date, datetime.min.time()
    time = parse_time(text)
    if time:
        return None, time
    match = re.fullmatch(rf"(.+?)(?:\s+at\s+|\s+|T)({TIME})", text)
    if match:
        date, time = parse_date(match.group(1)), parse_time(match.group(2))
        if date and time:
            return date, time
    raise ValueError(f"Cannot understand the date/time '{text}'. Try "
                     "'2023-10-28 15:00', 'Oct 28, 2023 at 3pm' or '15:00'")


# --- Timezones ---------------------------------------------------------------

def at(name, when):
    """The moment 'when' in the given timezone. Without a timezone of its own,
    'when' is taken as the time on the clock there."""
    zone = timezone(name)
    return when.astimezone(zone) if when.tzinfo else zone.localize(when)


def zones_for_abbreviation(abbreviation, when):
    """Zones that use an abbreviation at any time in the year of 'when'."""
    abbreviation = abbreviation.upper()
    # The zones we show go first, so that BST is London and not Guernsey
    candidates = dict.fromkeys([*load_zones(), *common_timezones])
    moments = [when] + [datetime(when.year, month, 1) for month in range(1, 13)]
    return [name for name in candidates
            if any(at(name, moment).tzname().upper() == abbreviation for moment in moments)]


def zones_for_place(text):
    """Zones whose name matches: whole city first, then words, then any part.

    Up to four letters can be an abbreviation we don't know, so they count only
    if they are a whole word somewhere: PET is Peru Time, not Petersburg.
    """
    def simplify(value):
        return " ".join(re.split(r"[\s_/-]+", value.lower())).strip()

    wanted = simplify(text)
    if not wanted:
        return []
    compact = wanted.replace(" ", "")
    if re.fullmatch(r"[a-z]{1,4}", wanted) and not any(
            wanted in simplify(name).split() for name in common_timezones):
        return []
    tests = (lambda name: simplify(name.split("/")[-1]).replace(" ", "") == compact,
             lambda name: f" {wanted}" in f" {simplify(name)}",
             lambda name: len(wanted) > 2 and wanted in simplify(name))
    for test in tests:
        found = [name for name in common_timezones if test(name)]
        if found:
            return found
    return []


def local_zone_name():
    """Name of the system's timezone, only to show it to the user."""
    name = os.environ.get("TZ")
    if name is None:
        try:
            name = os.readlink("/etc/localtime").split("zoneinfo/")[-1]
        except OSError:
            return "local time"
    try:
        return f"{timezone(name.removeprefix(':'))}, local time"
    except UnknownTimeZoneError:
        return "local time"


def format_offset(moment):
    offset = moment.strftime("%z")
    return f"UTC{offset[:3]}:{offset[3:5]}"


def choose(text, options):
    """Ask which one of {label: zone name} the user means."""
    print(f"'{text}' can mean more than one timezone:")
    for number, label in enumerate(options, 1):
        print(f"  {number}. {label}")
    names = list(options.values())
    while True:
        try:
            answer = input(f"Enter number (1-{len(names)}): ").strip()
        except (EOFError, KeyboardInterrupt):
            raise ValueError(f"No timezone chosen for '{text}'") from None
        if answer.isdecimal() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]


def find_zone(text, when):
    """Turn a timezone name, abbreviation, city or nickname into a timezone.

    The same abbreviation can be used in several places, so 'when' is needed to
    tell whether they share the same time. Only if they don't, we need to ask.
    """
    text = text.strip()
    try:
        return timezone(text)
    except UnknownTimeZoneError:
        pass

    if text.lower() in NICKNAMES:
        return timezone(NICKNAMES[text.lower()])

    names = zones_for_abbreviation(text, when)
    if names:
        by_offset = {}
        for name in names:
            by_offset.setdefault(at(name, when).utcoffset(), []).append(name)
        options = {}
        for group in by_offset.values():
            more = f" and {len(group) - 4} more" if len(group) > 4 else ""
            label = f"{format_offset(at(group[0], when))}: {', '.join(group[:4])}{more}"
            options[label] = group[0]
        name = names[0] if len(options) == 1 else choose(text, options)
        actual = at(name, when).tzname()
        if actual.upper() != text.upper():
            print(f"Warning: {name} is not on {text.upper()} on {when:%Y-%m-%d}, "
                  f"using {actual} ({format_offset(at(name, when))})")
        return timezone(name)

    names = zones_for_place(text)
    if not names:
        raise ValueError(f"Unknown timezone '{text}'")
    if len(names) > 15:
        raise ValueError(f"'{text}' matches {len(names)} timezones, "
                         "please be more specific")
    return timezone(names[0] if len(names) == 1
                    else choose(text, {name: name for name in names}))


# --- Command line ------------------------------------------------------------

def input_parser(argv=None):
    """Parser from commandline"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("when", nargs="*",
                        help="date and time, e.g. 2023-10-28 15:00. Without a "
                        "date it is today, without a time it is 00:00, without "
                        "both it is now")
    parser.add_argument("-t", "--timezone",
                        help="timezone of the date entered (default: local time)")
    parser.add_argument("-o", "--tozone",
                        help="show the result also in this timezone")
    args = parser.parse_args(argv)
    args.when = " ".join(args.when)

    # "-t 09:30" alone is a local time, not a timezone
    if not args.when and args.timezone and parse_time(args.timezone):
        args.when, args.timezone = args.timezone, None
    return args


def find_from_date(args):
    """Return the moment to translate, in UTC."""
    if not args.when:
        if args.timezone:
            print("Warning: no date or time given, using the current time")
        return datetime.now(UTC)

    date, time = parse_when(args.when)
    zone = None
    if args.timezone:
        zone = find_zone(args.timezone,
                         datetime.combine(date or datetime.now().date(), time))
        print(f"Timezone is {zone}")

    if date is None:
        date = datetime.now(zone).date()
        print(f"Warning: no date given, using {date} (today in "
              f"{zone or local_zone_name()})")
    wall_time = datetime.combine(date, time)
    # Without a zone, astimezone() takes it as the system's local time
    return (zone.localize(wall_time) if zone else wall_time).astimezone(UTC)


def create_output(from_date, zones):
    """Print the table of results"""
    rows = [(f"{name}:", f"{at(name, from_date):%Y-%m-%d %H:%M %Z}", comment)
            for name, comment in zones.items()]
    header = ("Timezone:", "TIME:", "Comment:")
    widths = [max(len(row[column]) for row in [header, *rows])
              for column in range(3)]
    lines = [f"| {row[0]:{widths[0]}} {row[1]:{widths[1]}}  {row[2]:{widths[2]}} |"
             for row in [header, *rows]]
    border = len(lines[0]) - 2
    print(f"+{'List of results':-^{border}}+")
    print("\n".join(lines))
    print(f"+{'-' * border}+")


def main():
    args = input_parser()
    try:
        from_date = find_from_date(args)
        zones = load_zones()
        if args.tozone:
            zone = find_zone(args.tozone, from_date)
            zones[str(zone)] = "*** THIS the time you WANT ***"
    except ValueError as error:
        raise SystemExit(f"Error: {error}") from None
    create_output(from_date, zones)


if __name__ == '__main__':
    main()
