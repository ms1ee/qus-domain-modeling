"""Date helpers for loan periods and due dates."""
from datetime import date, datetime, timedelta

from config.settings import DATE_FORMAT, LOAN_PERIOD_DAYS


def today_str():
    """Return today's date as YYYY-MM-DD."""
    return date.today().strftime(DATE_FORMAT)


def due_date_str(borrow_str):
    """Return the due date (borrow date + loan period) as YYYY-MM-DD, or None."""
    try:
        borrowed = datetime.strptime(str(borrow_str), DATE_FORMAT).date()
    except (TypeError, ValueError):
        return None
    return (borrowed + timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)


def is_overdue(borrow_str, return_str=None):
    """Return True if a loan is past its due date (as of return_str or today)."""
    due = due_date_str(borrow_str)
    if due is None:
        return False
    try:
        due_day = datetime.strptime(due, DATE_FORMAT).date()
        if return_str:
            compare_day = datetime.strptime(str(return_str), DATE_FORMAT).date()
        else:
            compare_day = date.today()
    except (TypeError, ValueError):
        return False
    return compare_day > due_day
