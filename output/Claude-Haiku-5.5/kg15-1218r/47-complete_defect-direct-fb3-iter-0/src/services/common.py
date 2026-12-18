"""Helpers shared by the service layer."""
from datetime import date, datetime, timedelta

from config.settings import DATE_FORMAT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service


def opt_text(value):
    """Return a stripped string, or None when the value is empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def normalize_date(value):
    """Normalize a date-like value to YYYY-MM-DD text (empty string when blank)."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().strftime(DATE_FORMAT)
    if isinstance(value, date):
        return value.strftime(DATE_FORMAT)
    return str(value).strip()


def today_str():
    """Return today's date as YYYY-MM-DD text."""
    return date.today().strftime(DATE_FORMAT)


def parse_date(text):
    """Parse a YYYY-MM-DD string into a date object."""
    return datetime.strptime(str(text).strip()[:10], DATE_FORMAT).date()


def due_date_for(borrow_time):
    """Return the due date for a loan started on borrow_time."""
    return parse_date(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)


def actor_id():
    """Return the student ID of the logged-in user, or 'system'."""
    user = auth_service.current_user
    return user["StudentId"] if user else "system"
