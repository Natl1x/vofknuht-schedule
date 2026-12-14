"""Calendar dates for the recurring teaching timetable."""

from datetime import date, timedelta


def visible_week_start(today=None):
    """Return this week's Monday, or next Monday during the weekend."""
    today = today or date.today()
    weekday = today.weekday()
    if weekday >= 5:
        return today + timedelta(days=7 - weekday)
    return today - timedelta(days=weekday)


def requested_week(value):
    """Normalize an optional ISO date to Monday; invalid values use this week."""
    if value:
        try:
            selected = date.fromisoformat(value)
            monday = selected - timedelta(days=selected.weekday())
            if date.min + timedelta(weeks=1) <= monday <= date.max - timedelta(weeks=1):
                return monday
        except ValueError:
            pass
    return visible_week_start()
