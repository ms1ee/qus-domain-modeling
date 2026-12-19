"""UserBook model: a borrowing, return or reservation record (user_book table)."""
from datetime import date, datetime, timedelta


def _to_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


class UserBook:
    """A circulation record: an active loan, a returned loan, or a reservation."""

    def __init__(self, record_id, student_id, book_id, borrow_time, return_time=None,
                 borrow_state=0, booking_state=0, create_time=None, update_time=None,
                 book_name=None, student_name=None):
        self.record_id = record_id
        self.student_id = student_id
        self.book_id = book_id
        self.borrow_time = borrow_time
        self.return_time = return_time
        self.borrow_state = int(borrow_state or 0)
        self.booking_state = int(booking_state or 0)
        self.create_time = create_time
        self.update_time = update_time
        self.book_name = book_name
        self.student_name = student_name

    @classmethod
    def from_row(cls, row):
        return cls(
            row.get("RecordId"),
            row.get("StudentId"),
            row.get("BookId"),
            row.get("BorrowTime"),
            row.get("ReturnTime"),
            row.get("BorrowState"),
            row.get("BookingState"),
            row.get("CreateTime"),
            row.get("UpdateTime"),
            row.get("BookName"),
            row.get("UserName"),
        )

    @property
    def is_borrowed(self):
        return self.borrow_state == 1

    @property
    def is_reservation(self):
        return self.borrow_state == 0 and self.booking_state > 0

    @property
    def is_returned(self):
        return self.borrow_state == 0 and self.booking_state == 0 and self.return_time is not None

    def due_date(self, loan_days):
        start = _to_date(self.borrow_time)
        if start is None:
            return None
        return start + timedelta(days=loan_days)

    def is_overdue(self, loan_days, today=None):
        if not self.is_borrowed:
            return False
        due = self.due_date(loan_days)
        if due is None:
            return False
        return (today or date.today()) > due
