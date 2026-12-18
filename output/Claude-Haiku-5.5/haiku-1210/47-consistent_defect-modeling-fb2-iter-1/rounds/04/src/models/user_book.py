"""Circulation record model (mirrors the `user_book` table)."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class UserBook:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row["RecordId"],
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
