"""Circulation record (maps to the `user_book` table)."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS


@dataclass
class LoanRecord:
    student_id: str
    book_id: str
    borrow_time: str | None = None
    return_time: str | None = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: str | None = None
    update_time: str | None = None
    book_name: str = ""

    @property
    def studentId(self):
        return self.student_id

    @property
    def bookId(self):
        return self.book_id

    @property
    def borrowTime(self):
        return self.borrow_time

    @property
    def returnTime(self):
        return self.return_time

    @property
    def borrowState(self):
        return self.borrow_state

    @property
    def bookingState(self):
        return self.booking_state

    @property
    def due_date(self):
        if not self.borrow_time:
            return None
        try:
            borrowed = datetime.strptime(str(self.borrow_time)[:10], "%Y-%m-%d").date()
        except ValueError:
            return None
        return borrowed + timedelta(days=LOAN_PERIOD_DAYS)

    @property
    def is_overdue(self) -> bool:
        due = self.due_date
        return bool(self.borrow_state and due and date.today() > due)

    @property
    def status_text(self) -> str:
        if self.borrow_state:
            return "OVERDUE" if self.is_overdue else "Borrowed"
        if self.booking_state > 0:
            return f"Reserved (queue #{self.booking_state})"
        return "Returned"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(int(row.get("BorrowState") or 0)),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            book_name=row.get("BookName") or "",
        )
