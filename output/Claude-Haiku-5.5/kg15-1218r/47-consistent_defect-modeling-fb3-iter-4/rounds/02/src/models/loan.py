"""Circulation record (loan or reservation) domain model."""
import datetime
from dataclasses import dataclass

from config.settings import LOAN_PERIOD_DAYS


@dataclass
class Loan:
    """A row of the user_book table: an active loan, a return, or a reservation."""

    loan_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: str | None
    borrow_state: bool
    reservation_queue: int
    create_time: str | None = None
    update_time: str | None = None
    book_title: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "Loan":
        return cls(
            loan_id=int(row["LoanId"]),
            student_id=str(row["StudentId"]),
            book_id=str(row["BookId"]),
            borrow_time=str(row["BorrowTime"]),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState") or 0),
            reservation_queue=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            book_title=row.get("BookName"),
        )

    @property
    def is_reservation(self) -> bool:
        return (not self.borrow_state) and self.reservation_queue > 0

    def due_date(self) -> datetime.date | None:
        try:
            start = datetime.date.fromisoformat(str(self.borrow_time)[:10])
        except ValueError:
            return None
        return start + datetime.timedelta(days=LOAN_PERIOD_DAYS)

    def is_overdue(self, today: datetime.date | None = None) -> bool:
        due = self.due_date()
        if not self.borrow_state or due is None:
            return False
        return (today or datetime.date.today()) > due
