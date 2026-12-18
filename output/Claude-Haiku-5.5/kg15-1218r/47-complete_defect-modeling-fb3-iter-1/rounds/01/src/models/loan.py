"""Circulation record (user_book) domain model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class Loan:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0

    @classmethod
    def from_row(cls, row):
        data = dict(row)
        return cls(
            record_id=data["RecordId"],
            student_id=data["StudentId"],
            book_id=data["BookId"],
            borrow_time=data["BorrowTime"],
            return_time=data.get("ReturnTime"),
            borrow_state=bool(data.get("BorrowState") or 0),
            booking_state=int(data.get("BookingState") or 0),
        )
