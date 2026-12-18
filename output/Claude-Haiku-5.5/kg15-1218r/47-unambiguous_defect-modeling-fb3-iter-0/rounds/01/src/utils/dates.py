"""Date helpers shared by the services. Dates are stored as YYYY-MM-DD strings."""

from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS

DATE_FORMAT = "%Y-%m-%d"


def today_str():
    return date.today().strftime(DATE_FORMAT)


def parse_date(value):
    """Parse a date-like value. Returns a date object or None."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    try:
        return datetime.strptime(text, DATE_FORMAT).date()
    except ValueError:
        return None


def add_days(value, days):
    base = parse_date(value) or date.today()
    return (base + timedelta(days=days)).strftime(DATE_FORMAT)


def days_between(start, end=None):
    """Number of days from start to end (end defaults to today). Returns 0 if unparseable."""
    start_date = parse_date(start)
    end_date = parse_date(end) if end is not None else date.today()
    if start_date is None or end_date is None:
        return 0
    return (end_date - start_date).days


def is_overdue(borrow_date, today=None):
    return days_between(borrow_date, today) > LOAN_PERIOD_DAYS
