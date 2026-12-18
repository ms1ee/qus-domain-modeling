"""Circulation record model mapped to the `user_book` table (loans and reservations)."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

from config.settings import LOAN_PERIOD_DAYS


def _parse_date(text):
    if not text:
        return None
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


@dataclass
class Loan:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None
    book_name: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row.get("RecordId"),
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(int(row.get("BorrowState") or 0)),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            book_name=row.get("BookName"),
        )

    def due_date(self):
        borrowed = _parse_date(self.borrow_time)
        if borrowed is None:
            return None
        return borrowed + timedelta(days=LOAN_PERIOD_DAYS)

    def is_overdue(self, today=None):
        today = today or date.today()
        due = self.due_date()
        return bool(self.borrow_state and due and today > due)

    def status_text(self, today=None):
        if not self.borrow_state and self.booking_state > 0:
            return f"Reserved (queue #{self.booking_state})"
        if self.borrow_state:
            return "Borrowed - OVERDUE" if self.is_overdue(today) else "Borrowed"
        return "Returned"
