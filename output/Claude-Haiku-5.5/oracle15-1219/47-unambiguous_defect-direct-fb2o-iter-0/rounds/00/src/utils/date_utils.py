"""Date helpers for circulation calculations (loan period, due dates, overdue checks)."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS


def today_str():
    """Return today's date as YYYY-MM-DD."""
    return date.today().isoformat()


def parse_date(text):
    """Parse the first 10 characters of a YYYY-MM-DD string; return None if invalid."""
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def due_date_str(borrow_time):
    """Return the due date (borrow date + loan period) as YYYY-MM-DD, or None."""
    start = parse_date(borrow_time)
    if start is None:
        return None
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time):
    """Return True if today is after the due date for the given borrow date."""
    start = parse_date(borrow_time)
    if start is None:
        return False
    return date.today() > start + timedelta(days=LOAN_PERIOD_DAYS)
