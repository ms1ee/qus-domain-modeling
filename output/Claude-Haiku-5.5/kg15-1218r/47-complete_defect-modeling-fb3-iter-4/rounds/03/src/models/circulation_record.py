"""Circulation record (user_book) domain model."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

from config import settings


def _text(value):
    return None if value is None else str(value)


@dataclass
class CirculationRecord:
    record_id: Optional[int] = None
    student_id: Optional[str] = None
    book_id: Optional[str] = None
    borrow_time: Optional[str] = None
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None
    book_name: Optional[str] = None
    user_name: Optional[str] = None

    @property
    def is_active_loan(self):
        return bool(self.borrow_state)

    @property
    def is_reservation(self):
        return (not self.borrow_state) and self.booking_state > 0

    def due_date(self):
        if not self.borrow_state or not self.borrow_time:
            return None
        try:
            borrowed = datetime.strptime(self.borrow_time, settings.DATE_FORMAT).date()
        except ValueError:
            return None
        return (borrowed + timedelta(days=settings.LOAN_PERIOD_DAYS)).strftime(settings.DATE_FORMAT)

    def is_overdue(self):
        if not self.borrow_state or not self.borrow_time:
            return False
        try:
            borrowed = datetime.strptime(self.borrow_time, settings.DATE_FORMAT).date()
        except ValueError:
            return False
        return (date.today() - borrowed).days > settings.LOAN_PERIOD_DAYS

    def status_text(self):
        if self.is_reservation:
            return f"Reserved (queue {self.booking_state})"
        if self.borrow_state:
            return "Overdue" if self.is_overdue() else "On loan"
        return "Returned"

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row.get("RecordId"),
            student_id=_text(row.get("StudentId")),
            book_id=_text(row.get("BookId")),
            borrow_time=_text(row.get("BorrowTime")),
            return_time=_text(row.get("ReturnTime")),
            borrow_state=int(row.get("BorrowState") or 0) == 1,
            booking_state=int(row.get("BookingState") or 0),
            create_time=_text(row.get("CreateTime")),
            update_time=_text(row.get("UpdateTime")),
            book_name=row.get("BookName"),
            user_name=row.get("UserName"),
        )

    def to_dict(self):
        return {
            "RecordId": self.record_id if self.record_id is not None else "",
            "StudentId": self.student_id or "",
            "UserName": self.user_name or "",
            "BookId": self.book_id or "",
            "BookName": self.book_name or "",
            "BorrowTime": self.borrow_time or "",
            "Due": self.due_date() or "",
            "ReturnTime": self.return_time or "",
            "Status": self.status_text(),
        }
