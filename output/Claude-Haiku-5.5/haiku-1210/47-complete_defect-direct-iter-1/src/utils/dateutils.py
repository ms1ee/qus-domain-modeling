"""Date helpers shared by the services."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS

DATE_FORMAT = "%Y-%m-%d"


def today_iso():
    """Return today's date in YYYY-MM-DD format."""
    return date.today().strftime(DATE_FORMAT)


def parse_date(text):
    """Return a date for a YYYY-MM-DD string, or None if it cannot be parsed."""
    if not text:
        return None
    try:
        return datetime.strptime(str(text).strip(), DATE_FORMAT).date()
    except ValueError:
        return None


def due_date_for(borrow_time_text):
    """Return the due date for a loan that started on the given date."""
    borrowed = parse_date(borrow_time_text)
    if borrowed is None:
        return None
    return borrowed + timedelta(days=LOAN_PERIOD_DAYS)


def is_overdue(borrow_time_text):
    """Return True when today is after the loan's due date."""
    due = due_date_for(borrow_time_text)
    return due is not None and date.today() > due
