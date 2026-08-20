"""Timezone-safe calendar arithmetic for the study plan.

All scheduler instants are UTC. The learner, however, thinks in local calendar
days: "today", "how many study days until my target", "am I behind for the
week". This module converts a UTC instant to a *local calendar date* in the
learner's configured timezone and counts study days between two local dates.

Correctness around DST and timezone boundaries is the whole point:

- The local date of a UTC instant depends on the offset in effect at that
  instant. ``2026-03-08T04:30Z`` is still March 7 in ``America/New_York`` (UTC-5
  before that year's spring-forward), so a card reviewed then counts toward the
  7th, not the 8th.
- Counting *calendar days* between two dates is done on ``date`` objects, which
  are offset-free, so a spring-forward day (23 real hours) and a fall-back day
  (25 real hours) each still count as exactly one day. Wall-clock arithmetic on
  aware datetimes would miscount those by an hour and, at midnight, by a day.

A study plan restricts progress to a set of weekdays (e.g. Mon-Fri). "Study
days remaining" counts only those weekdays, so pace math matches how the learner
actually studies.
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# ISO weekday numbers: Monday=1 .. Sunday=7 (matches ``date.isoweekday()``).
ALL_WEEKDAYS: frozenset[int] = frozenset(range(1, 8))


class UnknownTimezoneError(ValueError):
    """Raised when a configured timezone name is not a valid IANA zone."""


def resolve_timezone(name: str) -> ZoneInfo:
    """Return the :class:`ZoneInfo` for ``name`` or raise a clear error.

    Kept as the single validation seam so a bad timezone fails with an
    actionable message instead of a bare ``KeyError`` deep in date math.
    """
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, KeyError) as exc:  # KeyError: malformed key
        raise UnknownTimezoneError(
            f"Unknown timezone {name!r}; expected an IANA name like 'America/New_York'"
        ) from exc


def local_date(instant: dt.datetime, tz: ZoneInfo) -> dt.date:
    """Return the local calendar date of a UTC ``instant`` in timezone ``tz``.

    The instant must be timezone-aware (all app instants are UTC-aware). This is
    the DST-sensitive step: the same UTC instant can be two different local
    dates depending on the zone's offset at that moment.
    """
    if instant.tzinfo is None:
        raise ValueError("local_date requires a timezone-aware instant")
    return instant.astimezone(tz).date()


def normalize_study_days(days: frozenset[int] | set[int] | None) -> frozenset[int]:
    """Validate/normalize a set of ISO weekdays; ``None``/empty means every day.

    Empty is treated as "every day" rather than "never study" so a plan can
    never divide by zero study days or declare the learner permanently behind.
    """
    if not days:
        return ALL_WEEKDAYS
    invalid = {d for d in days if d < 1 or d > 7}
    if invalid:
        raise ValueError(f"study days must be ISO weekdays 1-7, got invalid {sorted(invalid)}")
    return frozenset(days)


def is_study_day(day: dt.date, study_days: frozenset[int]) -> bool:
    return day.isoweekday() in study_days


def count_study_days(
    start: dt.date,
    end: dt.date,
    study_days: frozenset[int],
    *,
    inclusive_start: bool = True,
    inclusive_end: bool = True,
) -> int:
    """Count configured study weekdays in the date range ``[start, end]``.

    Uses offset-free ``date`` objects so DST transitions never add or drop a
    day. Returns 0 when the (adjusted) range is empty. ``inclusive_*`` let a
    caller count "elapsed study days so far" (exclude today) vs "study days
    including today".
    """
    lo = start if inclusive_start else start + dt.timedelta(days=1)
    hi = end if inclusive_end else end - dt.timedelta(days=1)
    if hi < lo:
        return 0
    count = 0
    cursor = lo
    while cursor <= hi:
        if cursor.isoweekday() in study_days:
            count += 1
        cursor += dt.timedelta(days=1)
    return count
