"""Date helpers for borrow dates, due dates and overdue checks."""
from datetime import date, datetime, timedelta

from config.settings import DATE_FORMAT, LOAN_PERIOD_DAYS


def today_str():
    return date.today().strftime(DATE_FORMAT)


def parse_date(value):
    """Parse a YYYY-MM-DD value; return a date or None."""
    try:
        return datetime.strptime(str(value)[:10], DATE_FORMAT).date()
    except (ValueError, TypeError):
        return None


def due_date(borrow_time):
    """Return the due date string for a loan that started at borrow_time."""
    start = parse_date(borrow_time)
    if start is None:
        return "-"
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)


def is_overdue(borrow_time):
    """Return True when today is past the loan period for borrow_time."""
    start = parse_date(borrow_time)
    if start is None:
        return False
    return date.today() > start + timedelta(days=LOAN_PERIOD_DAYS)
