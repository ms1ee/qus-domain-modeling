"""Loan (user_book circulation record) domain model."""

from dataclasses import dataclass


@dataclass
class Loan:
    student_id: str
    book_id: str
    borrow_time: str
    return_time: str | None
    borrow_state: bool
    booking_state: int

    @classmethod
    def from_row(cls, row: dict) -> "Loan":
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
        )
