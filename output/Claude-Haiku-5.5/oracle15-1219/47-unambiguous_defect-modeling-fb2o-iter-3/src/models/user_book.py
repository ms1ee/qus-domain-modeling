"""Circulation record model (loans and reservations)."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class UserBook:
    """A circulation record linking a user and a book."""

    student_id: str
    book_id: str
    borrow_time: str
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row) -> "UserBook":
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row["ReturnTime"],
            borrow_state=int(row["BorrowState"] or 0) == 1,
            booking_state=int(row["BookingState"] or 0),
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )
