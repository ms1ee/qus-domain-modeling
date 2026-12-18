"""Circulation record model (table: user_book)."""

from dataclasses import dataclass
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS


@dataclass
class BorrowRecord:
    recordId: int | None
    studentId: str
    bookId: str
    borrowTime: str
    returnTime: str | None
    borrowState: bool
    bookingState: int
    createTime: str | None = None
    updateTime: str | None = None
    bookName: str | None = None

    @classmethod
    def from_row(cls, row) -> "BorrowRecord":
        return cls(
            recordId=row.get("RecordId"),
            studentId=row.get("StudentId") or "",
            bookId=row.get("BookId") or "",
            borrowTime=row.get("BorrowTime") or "",
            returnTime=row.get("ReturnTime"),
            borrowState=bool(row.get("BorrowState")),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
            bookName=row.get("BookName"),
        )

    @property
    def due_date(self) -> str | None:
        """Due date for active loans (borrow date + loan period)."""
        if not self.borrowState or not self.borrowTime:
            return None
        try:
            borrowed = date.fromisoformat(str(self.borrowTime)[:10])
        except ValueError:
            return None
        return (borrowed + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()

    def is_overdue(self, today: date | None = None) -> bool:
        due = self.due_date
        if due is None:
            return False
        today = today or date.today()
        return today > date.fromisoformat(due)

    def status_label(self) -> str:
        if self.borrowState:
            return "Borrowed (OVERDUE)" if self.is_overdue() else "Borrowed"
        if self.bookingState > 0:
            return f"Reserved, queue #{self.bookingState}"
        if self.returnTime:
            return "Returned"
        return "Reservation closed"
