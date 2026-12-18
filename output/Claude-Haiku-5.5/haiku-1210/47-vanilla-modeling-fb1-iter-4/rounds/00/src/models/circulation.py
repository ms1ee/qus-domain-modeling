"""Circulation record model and loan-date helpers."""
import datetime
from dataclasses import dataclass
from typing import Optional

from config.settings import LOAN_PERIOD_DAYS


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def due_date(borrow_time, period_days=LOAN_PERIOD_DAYS):
    """Return the due date (ISO string) for a loan, or '-' if unknown."""
    borrowed = _parse_date(borrow_time)
    if borrowed is None:
        return "-"
    return (borrowed + datetime.timedelta(days=period_days)).isoformat()


def is_overdue(borrow_time, period_days=LOAN_PERIOD_DAYS):
    """True when today is past the loan period for the given borrow date."""
    borrowed = _parse_date(borrow_time)
    if borrowed is None:
        return False
    return (datetime.date.today() - borrowed).days > period_days


@dataclass
class CirculationRecord:
    """One user-book circulation entry (loan or reservation)."""

    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: bool
    booking_state: int
    create_time: Optional[str] = None
    update_time: Optional[str] = None
    book_name: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        """Build a CirculationRecord from a database row dictionary."""
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0) == 1,
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            book_name=row.get("BookName"),
        )

    @property
    def status_text(self):
        if self.borrow_state:
            return "Borrowed"
        if self.booking_state > 0:
            return f"Reserved (queue {self.booking_state})"
        return "Returned"
