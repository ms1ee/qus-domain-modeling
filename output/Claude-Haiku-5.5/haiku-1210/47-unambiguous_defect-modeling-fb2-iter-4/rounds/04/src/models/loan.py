"""Loan (user_book) domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Loan:
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: bool
    booking_state: int
    create_time: Optional[str]
    update_time: Optional[str]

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
