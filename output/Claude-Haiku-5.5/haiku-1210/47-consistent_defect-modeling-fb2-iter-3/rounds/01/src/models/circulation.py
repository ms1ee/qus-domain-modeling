"""Circulation (loan / reservation / return) record model."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from config.settings import LOAN_PERIOD_DAYS


@dataclass
class Circulation:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: Optional[str] = None
    borrow_state: bool = False      # True while the book is on loan
    booking_state: int = 0          # reservation queue position (0 = not reserved)
    book_name: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def is_reservation(self):
        return (not self.borrow_state) and self.return_time is None and self.booking_state > 0

    @property
    def due_date(self):
        if not self.borrow_state:
            return None
        try:
            return date.fromisoformat(self.borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)
        except (TypeError, ValueError):
            return None

    @property
    def is_overdue(self):
        due = self.due_date
        return due is not None and date.today() > due

    @property
    def status_text(self):
        if self.borrow_state:
            return "OVERDUE" if self.is_overdue else "BORROWED"
        if self.return_time:
            return "RETURNED"
        if self.booking_state > 0:
            return f"RESERVED (queue #{self.booking_state})"
        return "UNKNOWN"

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row["Id"],
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
            book_name=row.get("BookName"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
