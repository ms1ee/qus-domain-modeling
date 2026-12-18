"""Circulation record model mapped to the `user_book` table."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from config.settings import LOAN_PERIOD_DAYS


def parse_date(text) -> Optional[date]:
    """Parse the leading YYYY-MM-DD part of a stored date/datetime string."""
    if not text:
        return None
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


@dataclass
class Circulation:
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: int
    booking_state: int
    book_name: Optional[str] = None
    student_name: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Circulation":
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0),
            booking_state=int(row.get("BookingState") or 0),
            book_name=row.get("BookName"),
            student_name=row.get("StudentName"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def is_borrowed(self) -> bool:
        return self.borrow_state == 1

    @property
    def is_reserved(self) -> bool:
        return self.booking_state > 0

    @property
    def due_date(self) -> Optional[date]:
        start = parse_date(self.borrow_time)
        if not self.is_borrowed or start is None:
            return None
        return start + timedelta(days=LOAN_PERIOD_DAYS)

    @property
    def is_overdue(self) -> bool:
        due = self.due_date
        return due is not None and date.today() > due

    @property
    def status(self) -> str:
        if self.is_borrowed:
            return "OVERDUE" if self.is_overdue else "Borrowed"
        if self.is_reserved:
            return f"Reserved (queue {self.booking_state})"
        return "Returned"

    def to_row(self) -> dict:
        due = self.due_date
        return {
            "StudentId": self.student_id,
            "StudentName": self.student_name or "-",
            "BookId": self.book_id,
            "BookName": self.book_name or "-",
            "BorrowTime": self.borrow_time or "-",
            "ReturnTime": self.return_time or "-",
            "DueDate": due.isoformat() if due else "-",
            "Status": self.status,
            "QueueNo": self.booking_state or "-",
        }
