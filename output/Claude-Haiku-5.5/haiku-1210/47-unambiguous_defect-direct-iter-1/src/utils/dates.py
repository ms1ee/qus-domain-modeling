"""Date helpers used for loan calculations and record timestamps."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS

DATE_FORMAT = "%Y-%m-%d"


def today_str():
    """Return today's date as YYYY-MM-DD."""
    return date.today().strftime(DATE_FORMAT)


def parse_date(text):
    """Parse a YYYY-MM-DD string into a date object, or return None."""
    if text is None:
        return None
    try:
        return datetime.strptime(str(text).strip()[:10], DATE_FORMAT).date()
    except ValueError:
        return None


def due_date_str(borrow_text):
    """Return the due date (borrow date + loan period) as YYYY-MM-DD, or None."""
    start = parse_date(borrow_text)
    if start is None:
        return None
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)


def is_overdue(borrow_text):
    """Return True when today is past the due date of a loan borrowed on borrow_text."""
    due = parse_date(due_date_str(borrow_text))
    return due is not None and date.today() > due
