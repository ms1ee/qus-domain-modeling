"""Loan (circulation record) domain model."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from config.settings import LOAN_DAYS


@dataclass
class Loan:
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str] = None
    borrow_status: int = 0
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None
    title: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Loan":
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_status=int(row.get("BorrowState") or 0),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            title=row.get("BookName"),
        )

    @property
    def is_active(self) -> bool:
        return self.borrow_status == 1

    def due_date(self) -> Optional[date]:
        if not self.borrow_time:
            return None
        return date.fromisoformat(self.borrow_time) + timedelta(days=LOAN_DAYS)

    def is_overdue(self, today: Optional[date] = None) -> bool:
        due = self.due_date()
        if not self.is_active or due is None:
            return False
        return (today or date.today()) > due
