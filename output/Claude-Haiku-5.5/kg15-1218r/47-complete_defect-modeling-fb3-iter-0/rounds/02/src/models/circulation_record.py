"""Circulation record domain model (row of the user_book table)."""


class CirculationRecord:
    """A borrowing, returning or reservation record."""

    def __init__(self, record_id, student_id, book_id, borrow_time, return_time=None,
                 borrow_state=False, booking_state=0, create_time=None, update_time=None):
        self.record_id = record_id
        self.student_id = student_id
        self.book_id = book_id
        self.borrow_time = borrow_time
        self.return_time = return_time
        self.borrow_state = bool(borrow_state)
        self.booking_state = int(booking_state or 0)
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        if not row:
            return None
        return cls(
            record_id=row.get("RecordId"),
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=row.get("BorrowState"),
            booking_state=row.get("BookingState") or 0,
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self):
        return {
            "RecordId": self.record_id,
            "StudentId": self.student_id,
            "BookId": self.book_id,
            "BorrowTime": self.borrow_time,
            "ReturnTime": self.return_time,
            "BorrowState": int(self.borrow_state),
            "BookingState": self.booking_state,
        }
