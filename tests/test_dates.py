from datetime import date

import pytest

from giveaway_finder.analysis.dates import campaign_status, find_dates, parse_dates
from giveaway_finder.models import Status


@pytest.mark.parametrize("text,expected", [
    ("Краен срок 31.08.2026", date(2026, 8, 31)),
    ("Срок за участие: 31/08/2026", date(2026, 8, 31)),
    ("Играта приключва на 31-08-2026", date(2026, 8, 31)),
    ("Deadline 2026-08-31", date(2026, 8, 31)),
    ("валидно до 31 август 2026", date(2026, 8, 31)),
    ("до 31-ви август 2026", date(2026, 8, 31)),
    ("Ends August 30, 2026", date(2026, 8, 30)),
])
def test_deadline_formats(text, expected):
    assert parse_dates(text, date(2026, 8, 13)).deadline == expected


def test_date_range_and_winner_date():
    text = "Играта се провежда от 1 август 2026 г. до 31 август 2026 г. Победителят ще бъде обявен на 2 септември 2026 г."
    result = parse_dates(text, date(2026, 8, 13))
    assert result.start_date == date(2026, 8, 1)
    assert result.deadline == date(2026, 8, 31)
    assert result.winner_announcement_date == date(2026, 9, 2)


@pytest.mark.parametrize("text", [
    "6.1 Participants must be adults.",
    "7.2 The organizer may amend the rules.",
    "10.3 Prizes cannot be exchanged.",
    "6.1 \u0423\u0447\u0430\u0441\u0442\u043d\u0438\u0446\u0438\u0442\u0435 \u0442\u0440\u044f\u0431\u0432\u0430 \u0434\u0430 \u0441\u0430 \u043f\u044a\u043b\u043d\u043e\u043b\u0435\u0442\u043d\u0438.",
    "7.2 \u041e\u0440\u0433\u0430\u043d\u0438\u0437\u0430\u0442\u043e\u0440\u044a\u0442 \u043c\u043e\u0436\u0435 \u0434\u0430 \u0438\u0437\u043c\u0435\u043d\u044f \u043f\u0440\u0430\u0432\u0438\u043b\u0430\u0442\u0430.",
])
def test_numbered_legal_sections_are_not_dates(text):
    assert find_dates(text, date(2026, 8, 13)) == []
    assert parse_dates(text, date(2026, 8, 13)).deadline is None


def test_bare_numeric_date_requires_and_accepts_deadline_context():
    assert parse_dates("Deadline 31.08", date(2026, 8, 13)).deadline == date(2026, 8, 31)
    assert parse_dates("Deadline 31.08.26", date(2026, 8, 13)).deadline == date(2026, 8, 31)
    assert parse_dates("\u041a\u0440\u0430\u0435\u043d \u0441\u0440\u043e\u043a 31.08", date(2026, 8, 13)).deadline == date(2026, 8, 31)


@pytest.mark.parametrize("start,deadline,expected", [
    (None, date(2026, 8, 31), Status.ACTIVE),
    (date(2026, 9, 1), date(2026, 9, 30), Status.UPCOMING),
    (None, date(2025, 12, 31), Status.EXPIRED),
    (None, None, Status.UNKNOWN),
])
def test_status(start, deadline, expected):
    assert campaign_status(start, deadline, date(2026, 8, 13)) == expected
