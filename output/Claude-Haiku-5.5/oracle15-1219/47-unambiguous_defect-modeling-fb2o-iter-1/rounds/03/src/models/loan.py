"""Loan (borrowing record) and Reservation (queue entry) models, both stored in `user_book`."""
from dataclasses import dataclass
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS


def parse_date(text):
    """Parse a YYYY-MM-DD string into a date. Returns None if empty or invalid."""
    if not text:
        return None
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


@dataclass
class Loan:
    student_id: str
    book_id: str
    borrow_time: str | None
    return_time: str | None
    borrow_state: bool
    booking_state: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def due_date(self):
        borrowed = parse_date(self.borrow_time)
        return borrowed + timedelta(days=LOAN_PERIOD_DAYS) if borrowed else None

    def is_overdue(self, today=None):
        today = today or date.today()
        due = self.due_date
        return bool(self.borrow_state and due and today > due)


@dataclass
class Reservation:
    student_id: str
    book_id: str
    queue_position: int
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            queue_position=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
