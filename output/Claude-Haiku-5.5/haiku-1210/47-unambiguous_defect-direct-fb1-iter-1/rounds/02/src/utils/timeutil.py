"""Date helpers. Dates are stored as 'YYYY-MM-DD' text."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS

DATE_FORMAT = "%Y-%m-%d"


def today_str():
    return date.today().strftime(DATE_FORMAT)


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def file_timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def add_days(date_str, days):
    base = datetime.strptime(str(date_str)[:10], DATE_FORMAT).date()
    return (base + timedelta(days=days)).strftime(DATE_FORMAT)


def due_date_for(borrow_date_str):
    """Return the due date of a loan that started on the given date."""
    return add_days(borrow_date_str, LOAN_PERIOD_DAYS)


def is_overdue(borrow_date_str, today=None):
    """Return True when today is after the loan due date."""
    today = today or today_str()
    return today > due_date_for(borrow_date_str)
