"""Shared helpers and SQL fragments for the service layer."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS

ACTIVE_LOAN_SQL = "BorrowState = 1"
ACTIVE_RESERVATION_SQL = "BorrowState = 0 AND BookingState > 0"


def clean_text(value):
    """Return the value as a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def today_iso():
    """Current local date in YYYY-MM-DD format."""
    return date.today().isoformat()


def parse_date(value):
    """Parse a YYYY-MM-DD (or longer ISO timestamp) string; return None if invalid."""
    text = clean_text(value)
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def due_date_for(borrow_time):
    """Due date of a loan that started on borrow_time."""
    start = parse_date(borrow_time)
    if start is None:
        return None
    return start + timedelta(days=LOAN_PERIOD_DAYS)


def is_overdue(borrow_time):
    """True when today is after the due date of a loan."""
    due = due_date_for(borrow_time)
    return due is not None and date.today() > due


def current_actor():
    """StudentId of the logged-in user, used for log entries."""
    from services.auth_service import auth_service  # local import avoids import cycles
    user = auth_service.current_user
    return user["StudentId"] if user else "system"
