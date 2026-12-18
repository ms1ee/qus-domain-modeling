"""Circulation (loan and reservation) record model."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from config import settings


def due_date_for(borrow_time):
    """Return the due date (YYYY-MM-DD) for a borrow date, or None if the date is invalid."""
    if not borrow_time:
        return None
    try:
        start = date.fromisoformat(str(borrow_time))
    except ValueError:
        return None
    return (start + timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()


@dataclass
class Circulation:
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

    @property
    def due_date(self):
        return due_date_for(self.borrow_time)

    @property
    def is_overdue(self):
        due = self.due_date
        if not self.borrow_state or due is None:
            return False
        return date.today().isoformat() > due

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row["RecordId"],
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row["ReturnTime"],
            borrow_state=bool(row["BorrowState"]),
            booking_state=int(row["BookingState"] or 0),
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
            book_name=row["BookName"],
        )
