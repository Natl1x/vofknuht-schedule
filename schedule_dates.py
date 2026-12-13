"""Calendar dates for the recurring teaching timetable."""

from datetime import date, timedelta


def visible_week_start(today=None):
    """Return this week's Monday, or next Monday during the weekend."""
    today = today or date.today()
    weekday = today.weekday()
    if weekday >= 5:
        return today + timedelta(days=7 - weekday)
    return today - timedelta(days=weekday)
