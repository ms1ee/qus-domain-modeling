"""Circulation record (loan or reservation) domain model."""

import datetime
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

from config.settings import LOAN_PERIOD_DAYS


@dataclass
class Loan:
    loan_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: Optional[str]
    borrow_state: int
    booking_state: int
    title: str = ""
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def is_borrowed(self):
        return int(self.borrow_state or 0) == 1

    @property
    def is_reservation(self):
        return (not self.is_borrowed) and int(self.booking_state or 0) > 0

    @property
    def due_date(self):
        try:
            borrowed = datetime.date.fromisoformat(str(self.borrow_time))
        except (TypeError, ValueError):
            return None
        return (borrowed + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()

    def is_overdue(self, today=None):
        if not self.is_borrowed:
            return False
        today = today or datetime.date.today()
        due = self.due_date
        return due is not None and datetime.date.fromisoformat(due) < today

    @property
    def status(self):
        if self.is_borrowed:
            return "Overdue" if self.is_overdue() else "Borrowed"
        if self.is_reservation:
            return f"Reserved (queue #{self.booking_state})"
        return "Returned"

    @classmethod
    def from_row(cls, row):
        return cls(
            loan_id=row["LoanId"],
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0),
            booking_state=int(row.get("BookingState") or 0),
            title=row.get("BookName") or "",
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
