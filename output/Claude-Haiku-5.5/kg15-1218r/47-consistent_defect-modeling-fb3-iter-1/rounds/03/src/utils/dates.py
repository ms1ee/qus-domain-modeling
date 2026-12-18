"""Date helpers used by the circulation logic."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS

DATE_FORMAT = "%Y-%m-%d"


def today_str() -> str:
    """Return today's date as YYYY-MM-DD."""
    return date.today().strftime(DATE_FORMAT)


def add_days(date_str: str, days: int) -> str:
    """Return date_str shifted by the given number of days."""
    base = datetime.strptime(date_str, DATE_FORMAT).date()
    return (base + timedelta(days=days)).strftime(DATE_FORMAT)


def due_date(borrow_date: str) -> str:
    """Return the due date for a loan started on borrow_date."""
    return add_days(borrow_date, LOAN_PERIOD_DAYS)


def is_overdue(borrow_date: str, today: str | None = None) -> bool:
    """True when the loan period for borrow_date has expired."""
    return (today or today_str()) > due_date(borrow_date)
