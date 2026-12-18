"""Circulation record entity (one row of the user_book table)."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_DAYS


def parse_date(value):
    """Parse a YYYY-MM-DD value into a date, or return None."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


class CirculationRecord:
    def __init__(self, record_id, student_id, book_id, borrow_time, return_time=None,
                 borrow_state=False, booking_state=0, book_name=None, student_name=None,
                 create_time=None, update_time=None):
        self.record_id = record_id
        self.student_id = student_id
        self.book_id = book_id
        self.borrow_time = borrow_time
        self.return_time = return_time
        self.borrow_state = bool(borrow_state)
        self.booking_state = int(booking_state or 0)
        self.book_name = book_name
        self.student_name = student_name
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row.get("Id"),
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=row.get("BorrowState") == 1,
            booking_state=row.get("BookingState") or 0,
            book_name=row.get("BookName"),
            student_name=row.get("StudentName"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def due_date(self):
        start = parse_date(self.borrow_time)
        return start + timedelta(days=LOAN_DAYS) if start else None

    def is_overdue(self, today=None) -> bool:
        if not self.borrow_state:
            return False
        due = self.due_date()
        if due is None:
            return False
        return (today or date.today()) > due

    def is_reservation(self) -> bool:
        return self.booking_state > 0

    def __repr__(self):
        return f"CirculationRecord(id={self.record_id}, student={self.student_id}, book={self.book_id})"
