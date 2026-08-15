from __future__ import annotations

import re
from datetime import date

from ..models import DateCandidate, DateEvidence, Status

MONTHS = {
    "януари": 1, "ян": 1, "january": 1, "jan": 1,
    "февруари": 2, "фев": 2, "february": 2, "feb": 2,
    "март": 3, "мар": 3, "march": 3, "mar": 3,
    "април": 4, "апр": 4, "april": 4, "apr": 4,
    "май": 5, "may": 5, "юни": 6, "june": 6, "jun": 6,
    "юли": 7, "july": 7, "jul": 7, "август": 8, "авг": 8, "august": 8, "aug": 8,
    "септември": 9, "септ": 9, "september": 9, "sep": 9,
    "октомври": 10, "окт": 10, "october": 10, "oct": 10,
    "ноември": 11, "ное": 11, "november": 11, "nov": 11,
    "декември": 12, "дек": 12, "december": 12, "dec": 12,
}
MONTH_PATTERN = "|".join(sorted(map(re.escape, MONTHS), key=len, reverse=True))
EN_MONTH_PATTERN = "|".join(sorted((re.escape(name) for name in MONTHS if name.isascii()), key=len, reverse=True))
NUMERIC_RE = re.compile(r"(?<!\d)(?:(?P<iso_y>20\d{2})[-/.](?P<iso_m>0?[1-9]|1[0-2])[-/.](?P<iso_d>[0-3]?\d)|(?P<d>[0-3]?\d)[./-](?P<m>0?[1-9]|1[0-2])(?:[./-](?P<y>20\d{2}|\d{2}))?)(?!\d|[/-]|\.\d)")
WORD_RE = re.compile(rf"(?<!\d)(?P<d>[0-3]?\d)(?:-?(?:ви|ри|ти|ми))?\s+(?P<m>{MONTH_PATTERN})(?:\s+(?P<y>20\d{{2}}))?", re.I)
EN_RE = re.compile(rf"(?P<m>{EN_MONTH_PATTERN})\s+(?P<d>[0-3]?\d)(?:st|nd|rd|th)?(?:,?\s+(?P<y>20\d{{2}}))?", re.I)

DEADLINE_SIGNALS = (
    (r"краен срок(?: за участие)?", 125), (r"срокът? за участие", 120),
    (r"играта (?:е до|приключва)", 115), (r"кампанията приключва", 115),
    (r"валидн(?:а|о) до", 110), (r"период(?:ът)? на играта.{0,30}до", 108),
    (r"можете да участвате до", 105), (r"участие до", 100),
    (r"регистрац(?:ия|иите) до", 100), (r"регистрирай(?:те)?.{0,35}до", 95),
    (r"(?:ends|deadline|entry closes|valid until)", 115),
)
START_SIGNALS = (r"започва", r"начало", r"провежда от", r"валидна от", r"период(?:ът)? от", r"starts", r"from")
WINNER_SIGNALS = (r"победител(?:ят|ите)?.{0,35}(?:обявен|обявени)", r"обявяване на победител", r"winner announcement", r"winner.{0,25}announced")
DRAW_SIGNALS = (r"тегленето.{0,35}(?:проведе|извърш)", r"теглене на наград", r"draw date", r"drawing")
PUBLICATION_SIGNALS = (r"публикувано на", r"дата на публикуване", r"последна актуализация", r"updated", r"datepublished", r"datemodified")
MEASUREMENT_AFTER = re.compile(r"^\s*(?:(?:ah|wh|w|kw|v|kg|km|cm|mm|инч|inch|литр|ml|gb|tb)\b|[-–]?\s*финал\w*)", re.I)


EXTRA_DEADLINE_SIGNALS = (
    (r"\u0438\u0433\u0440\u0430\u0442\u0430 \u043f\u0440\u043e\u0434\u044a\u043b\u0436\u0430\u0432\u0430 \u0434\u043e", 120),
    (r"\u0443\u0447\u0430\u0441\u0442\u0432\u0430\u0439(?:\u0442\u0435)? \u0434\u043e", 115),
    (r"\u0432 \u043f\u0435\u0440\u0438\u043e\u0434\u0430", 110),
    (r"\u043a\u0430\u043c\u043f\u0430\u043d\u0438\u044f\u0442\u0430 \u0435 \u0432\u0430\u043b\u0438\u0434\u043d\u0430 \u0434\u043e", 120),
    (r"(?:giveaway ends|ends on|promotion runs until)", 120),
)
COMPACT_NUMERIC_RANGE = re.compile(
    r"(?<!\d)(?P<d1>[0-3]?\d)(?:[./](?P<m1>0?[1-9]|1[0-2]))?(?:[./](?P<y1>20\d{2}))?\s*[-\u2013\u2014]\s*"
    r"(?P<d2>[0-3]?\d)[./](?P<m2>0?[1-9]|1[0-2])[./](?P<y2>20\d{2})(?!\d)"
)
COMPACT_WORD_RANGE = re.compile(
    rf"(?P<prefix>\b\u043e\u0442\s+)(?P<d1>[0-3]?\d)\s+\u0434\u043e\s+(?P<d2>[0-3]?\d)\s+(?P<m>{MONTH_PATTERN})\s+(?P<y>20\d{{2}})",
    re.I,
)


def _expand_compact_ranges(text: str) -> str:
    def numeric(match: re.Match[str]) -> str:
        month = match.group("m1") or match.group("m2")
        year = match.group("y1") or match.group("y2")
        if not match.group("y1") and match.group("m1") and int(match.group("m1")) > int(match.group("m2")):
            year = str(int(match.group("y2")) - 1)
        return f'{match.group("d1")}.{month}.{year} - {match.group("d2")}.{match.group("m2")}.{match.group("y2")}'

    def words(match: re.Match[str]) -> str:
        return f'{match.group("prefix")}{match.group("d1")} {match.group("m")} {match.group("y")} \u0434\u043e {match.group("d2")} {match.group("m")} {match.group("y")}'

    return COMPACT_WORD_RANGE.sub(words, COMPACT_NUMERIC_RANGE.sub(numeric, text))


def _has_bare_numeric_context(text: str, start: int, end: int) -> bool:
    """Require semantic date context before accepting ambiguous values like 6.1."""
    local = text[max(0, start - 120):min(len(text), end + 80)].lower()
    before = text[max(0, start - 55):start].lower()
    patterns = (
        *(pattern for pattern, _ in (*DEADLINE_SIGNALS, *EXTRA_DEADLINE_SIGNALS)),
        *START_SIGNALS,
        *WINNER_SIGNALS,
        *DRAW_SIGNALS,
        *PUBLICATION_SIGNALS,
        r"(?:\u043f\u0435\u0440\u0438\u043e\u0434|\u0434\u0430\u0442\u0430|period|date)",
    )
    if any(re.search(pattern, local, re.I) for pattern in patterns):
        return True
    return bool(re.search(r"(?:\b\u0434\u043e|\b\u043e\u0442|\bto|\bfrom)\s*(?:23:59\s*)?$", before, re.I))


def _safe_date(day: int, month: int, year: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _raw_dates(text: str, today: date) -> list[tuple[date, int, int, str, bool]]:
    found: list[tuple[date, int, int, str, bool]] = []
    occupied: list[tuple[int, int]] = []
    for regex in (NUMERIC_RE, WORD_RE, EN_RE):
        for match in regex.finditer(text):
            if any(match.start() < end and match.end() > start for start, end in occupied):
                continue
            gd = match.groupdict()
            explicit_year = bool(gd.get("iso_y") or gd.get("y"))
            if gd.get("iso_y"):
                day, month, year = int(gd["iso_d"]), int(gd["iso_m"]), int(gd["iso_y"])
            else:
                day = int(gd["d"])
                raw_month = gd["m"].lower()
                month = int(raw_month) if raw_month.isdigit() else MONTHS[raw_month]
                year = int(gd["y"]) if gd.get("y") else today.year
                if gd.get("y") and year < 100:
                    year += 2000
                candidate = _safe_date(day, month, year)
                if not explicit_year and candidate and candidate < today and (today - candidate).days > 180:
                    year += 1
            value = _safe_date(day, month, year)
            if not value:
                continue
            # Suppress decimal measurements such as battery capacity "12.5 Ah".
            if not explicit_year and regex is NUMERIC_RE and MEASUREMENT_AFTER.search(text[match.end():match.end() + 20]):
                continue
            if not explicit_year and regex is NUMERIC_RE and not _has_bare_numeric_context(text, match.start(), match.end()):
                continue
            occupied.append((match.start(), match.end()))
            found.append((value, match.start(), match.end(), match.group(0), explicit_year))
    return sorted(found, key=lambda item: item[1])


def find_dates(text: str, today: date | None = None) -> list[tuple[date, int, int]]:
    today = today or date.today()
    return [(value, start, end) for value, start, end, _, _ in _raw_dates(text, today)]


def _clause(text: str, start: int, end: int) -> str:
    left_boundaries = [text.rfind(mark, 0, start) for mark in ("\n", ".", "!", "?", ";")]
    left = max(left_boundaries) + 1
    right_candidates = [pos for mark in ("\n", ".", "!", "?", ";") if (pos := text.find(mark, end)) >= 0]
    right = min(right_candidates) if right_candidates else min(len(text), end + 180)
    return " ".join(text[left:right].split())[:360]


def date_candidates(text: str, today: date | None = None, source_region: str = "main") -> list[DateCandidate]:
    today = today or date.today()
    text = _expand_compact_ranges(text)
    lower = text.lower()
    candidates: list[DateCandidate] = []
    region_bonus = {"rules": 35, "main": 25, "heading": 20, "metadata": -70, "related": -80, "sidebar": -80, "footer": -100}.get(source_region, 0)
    for value, start, end, _, explicit_year in _raw_dates(text, today):
        evidence = _clause(text, start, end)
        clause_lower = evidence.lower()
        before = lower[max(0, start - 130):start]
        signal_type = "UNKNOWN"
        score = region_bonus + (10 if explicit_year else 0)
        if any(re.search(pattern, clause_lower, re.I) for pattern in PUBLICATION_SIGNALS) or re.search(r"\b(?:posted|published)\b", clause_lower, re.I) or source_region == "metadata":
            signal_type, score = "PUBLICATION_DATE", score - 80
        if any(re.search(pattern, clause_lower, re.I) for pattern in WINNER_SIGNALS):
            signal_type, score = "WINNER_ANNOUNCEMENT", region_bonus + 110
        elif any(re.search(pattern, clause_lower, re.I) for pattern in DRAW_SIGNALS):
            signal_type, score = "DRAW_DATE", region_bonus + 110
        elif any(re.search(pattern, clause_lower, re.I) for pattern in START_SIGNALS):
            signal_type, score = "START_DATE", region_bonus + 80
        best_deadline = 0
        for pattern, weight in (*DEADLINE_SIGNALS, *EXTRA_DEADLINE_SIGNALS):
            if re.search(pattern, clause_lower, re.I):
                best_deadline = max(best_deadline, weight)
        # A nearby "до/to" directly before the candidate is useful, but never dominant alone.
        if re.search(r"(?:\bдо|\bto)\s*(?:23:59\s*(?:часа?)?\s*(?:на\s*)?)?$", before[-45:], re.I):
            best_deadline = max(best_deadline, 80)
        if best_deadline and signal_type not in ("WINNER_ANNOUNCEMENT", "DRAW_DATE", "PUBLICATION_DATE"):
            signal_type, score = "DEADLINE", region_bonus + best_deadline + (10 if explicit_year else 0)
        candidates.append(DateCandidate(value, evidence, source_region, signal_type, score, start, end))
    # Explicit ranges: the first date is a start and the second is the deadline.
    for first, second in zip(candidates, candidates[1:]):
        between = text[first.end:second.start]
        lead = text[max(0, first.start - 50):first.start].lower()
        if len(between) <= 45 and (re.search(r"(?:\bдо\b|\bto\b)", between, re.I) or (re.search(r"[-–—]", between) and re.search(r"(?:период|валидн|кампания|игра)", lead, re.I))):
            if first.signal_type not in ("WINNER_ANNOUNCEMENT", "DRAW_DATE", "PUBLICATION_DATE"):
                first.signal_type, first.confidence_score = "START_DATE", region_bonus + 110
            if second.signal_type not in ("WINNER_ANNOUNCEMENT", "DRAW_DATE", "PUBLICATION_DATE"):
                second.signal_type, second.confidence_score = "DEADLINE", region_bonus + 120
    return candidates


def parse_dates(text: str, today: date | None = None, regions: list[tuple[str, str]] | None = None) -> DateEvidence:
    today = today or date.today()
    regions = regions or [("main", text)]
    candidates: list[DateCandidate] = []
    for region, region_text in regions:
        candidates.extend(date_candidates(region_text, today, region))
    evidence = DateEvidence(candidates=candidates)
    def best(role: str) -> DateCandidate | None:
        options = [c for c in candidates if c.signal_type == role]
        return max(options, key=lambda c: (c.confidence_score, c.parsed_date)) if options else None
    start = best("START_DATE")
    deadline = best("DEADLINE")
    winner = best("WINNER_ANNOUNCEMENT")
    draw = best("DRAW_DATE")
    evidence.start_date = start.parsed_date if start else None
    evidence.deadline = deadline.parsed_date if deadline else None
    evidence.winner_announcement_date = winner.parsed_date if winner else None
    evidence.draw_date = draw.parsed_date if draw else None
    if deadline:
        evidence.deadline_evidence = deadline.evidence
        evidence.confidence = min(100, max(0, deadline.confidence_score))
    else:
        # Only use an untyped future date as a cautious fallback.
        unknown_future = [c for c in candidates if c.signal_type == "UNKNOWN" and c.parsed_date >= today and c.source_region in ("main", "rules")]
        if unknown_future:
            fallback = max(unknown_future, key=lambda c: (c.confidence_score, -abs((c.parsed_date - today).days)))
            evidence.deadline = fallback.parsed_date
            evidence.deadline_evidence = fallback.evidence
            evidence.confidence = 30
    evidence.conflicting = bool(evidence.start_date and evidence.deadline and evidence.start_date > evidence.deadline)
    # If a weak past selection competes with a strong future deadline, always prefer the latter.
    future_deadlines = [c for c in candidates if c.signal_type == "DEADLINE" and c.parsed_date >= today]
    if evidence.deadline and evidence.deadline < today and future_deadlines:
        future = max(future_deadlines, key=lambda c: c.confidence_score)
        if future.confidence_score >= evidence.confidence - 10:
            evidence.deadline = future.parsed_date
            evidence.deadline_evidence = future.evidence
            evidence.confidence = min(100, future.confidence_score)
    return evidence


def campaign_status(start: date | None, deadline: date | None, today: date | None = None, deadline_confidence: int = 100) -> Status:
    today = today or date.today()
    if start and start > today:
        return Status.UPCOMING
    if deadline:
        if deadline < today and deadline_confidence < 55:
            return Status.UNKNOWN
        return Status.ACTIVE if deadline >= today else Status.EXPIRED
    return Status.UNKNOWN
