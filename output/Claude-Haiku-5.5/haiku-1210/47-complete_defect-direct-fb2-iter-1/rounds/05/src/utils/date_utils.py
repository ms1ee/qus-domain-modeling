"""Date helpers for circulation (loan period, due dates, overdue checks)."""
from datetime import date, datetime, timedelta

from config.settings import APP_SETTINGS

DATE_FORMAT = "%Y-%m-%d"


def today_str():
    return date.today().strftime(DATE_FORMAT)


def parse_date(value):
    """Parse a YYYY-MM-DD string (or the first 10 characters of one); None if invalid."""
    if value is None:
        return None
    try:
        return datetime.strptime(str(value)[:10], DATE_FORMAT).date()
    except ValueError:
        return None


def compute_due_date(borrow_time):
    """Return the due date (borrow date + configured loan period) as a string."""
    start = parse_date(borrow_time)
    if start is None:
        return ""
    return (start + timedelta(days=APP_SETTINGS["loan_period_days"])).strftime(DATE_FORMAT)


def is_overdue(borrow_time, return_time=None):
    """A loan is overdue when it is not returned and today is after the due date."""
    if return_time:
        return False
    due = parse_date(compute_due_date(borrow_time))
    return due is not None and date.today() > due
