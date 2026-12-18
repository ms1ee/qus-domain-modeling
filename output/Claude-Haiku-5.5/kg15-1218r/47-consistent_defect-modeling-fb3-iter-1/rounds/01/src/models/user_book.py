"""Circulation record model (loans and reservations)."""
from dataclasses import dataclass


@dataclass
class UserBook:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: str | None = None
    borrow_state: int = 0
    booking_state: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @property
    def is_borrowed(self) -> bool:
        return self.borrow_state == 1

    @property
    def is_reservation(self) -> bool:
        return self.booking_state > 0

    @classmethod
    def from_row(cls, row: dict) -> "UserBook":
        return cls(
            record_id=int(row["RecordId"]),
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
