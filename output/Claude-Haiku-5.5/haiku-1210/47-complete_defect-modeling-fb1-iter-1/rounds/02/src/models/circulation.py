"""Circulation record model (loans and reservations)."""
import datetime
from dataclasses import dataclass
from typing import Optional

from config.settings import LOAN_DAYS


def _parse_date(text):
    if not text:
        return None
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


@dataclass
class Circulation:
    record_id: Optional[int]
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: bool
    booking_state: int
    book_name: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row.get("RecordId"),
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
            book_name=row.get("BookName"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def is_reservation(self):
        return (not self.borrow_state) and self.booking_state > 0

    @property
    def due_date(self):
        borrowed = _parse_date(self.borrow_time)
        if not self.borrow_state or borrowed is None:
            return None
        return (borrowed + datetime.timedelta(days=LOAN_DAYS)).isoformat()

    @property
    def is_overdue(self):
        due = self.due_date
        if due is None:
            return False
        return datetime.date.today() > datetime.date.fromisoformat(due)

    # camelCase aliases matching the domain model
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
    def createTime(self):
        return self.create_time

    @property
    def updateTime(self):
        return self.update_time
