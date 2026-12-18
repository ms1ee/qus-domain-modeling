"""Circulation record domain model (one row of the user_book table)."""

from dataclasses import dataclass


@dataclass
class CirculationRecord:
    student_id: str
    book_id: str
    borrow_time: str | None = None
    return_time: str | None = None
    borrow_status: bool = False
    booking_state: int = 0
    record_id: int | None = None
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "CirculationRecord":
        return cls(
            student_id=row.get("StudentId") or "",
            book_id=row.get("BookId") or "",
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_status=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
            record_id=row.get("RecordId"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
