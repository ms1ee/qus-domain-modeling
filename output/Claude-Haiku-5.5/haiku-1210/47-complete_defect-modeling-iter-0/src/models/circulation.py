"""Circulation record model (one row of user_book)."""
from dataclasses import dataclass
from typing import Optional


def _opt(row, key):
    value = row.get(key)
    return None if value is None else str(value)


@dataclass
class CirculationRecord:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None
    book_name: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=int(row["RecordId"]),
            student_id=str(row["StudentId"]),
            book_id=str(row["BookId"]),
            borrow_time=str(row["BorrowTime"]),
            return_time=_opt(row, "ReturnTime"),
            borrow_state=bool(int(row.get("BorrowState") or 0)),
            booking_state=int(row.get("BookingState") or 0),
            create_time=_opt(row, "CreateTime"),
            update_time=_opt(row, "UpdateTime"),
            book_name=_opt(row, "BookName"),
        )
