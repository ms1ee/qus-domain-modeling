"""Circulation (loan and reservation) domain model."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS


def parse_date(value):
    """Parse a YYYY-MM-DD string into a date object; return None if not possible."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


class Circulation:
    """Represents one row of the user_book table (loan, return or reservation)."""

    def __init__(self, student_id, book_id, borrow_time=None, return_time=None,
                 borrow_state=0, booking_state=0, book_name=None,
                 create_time=None, update_time=None):
        self.student_id = student_id
        self.book_id = book_id
        self.book_name = book_name
        self.borrow_time = borrow_time
        self.return_time = return_time
        self.borrow_state = 1 if int(borrow_state or 0) else 0
        self.booking_state = int(booking_state or 0)
        self.create_time = create_time
        self.update_time = update_time

    @property
    def is_borrowed(self):
        return self.borrow_state == 1

    @property
    def is_reservation(self):
        return self.booking_state > 0

    @property
    def due_date(self):
        start = parse_date(self.borrow_time)
        if start is None:
            return None
        return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()

    def is_overdue(self, today=None):
        """A loan still held after the loan period is overdue."""
        if not self.is_borrowed or self.return_time:
            return False
        start = parse_date(self.borrow_time)
        if start is None:
            return False
        today = today or date.today()
        return (today - start).days > LOAN_PERIOD_DAYS

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=row.get("BorrowState"),
            booking_state=row.get("BookingState"),
            book_name=row.get("BookName"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
