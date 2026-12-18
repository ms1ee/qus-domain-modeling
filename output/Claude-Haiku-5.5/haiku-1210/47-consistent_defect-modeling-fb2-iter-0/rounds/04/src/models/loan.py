"""Loan (circulation record) domain model."""
from dataclasses import dataclass


@dataclass
class Loan:
    loan_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: str | None = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            loan_id=row.get("LoanId"),
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0) == 1,
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def status(self):
        if self.borrow_state:
            return "Borrowed"
        if self.booking_state > 0 and self.return_time is None:
            return f"Reserved (queue {self.booking_state})"
        return "Returned"
