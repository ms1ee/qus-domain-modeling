"""Circulation domain model (row of the ``user_book`` table)."""
from datetime import date, timedelta


def parse_date(text):
    """Parse a YYYY-MM-DD string into a date, or return None."""
    if not text:
        return None
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


class Circulation:
    """A loan, a return record or a reservation record."""

    def __init__(self, record_id=None, student_id=None, book_id=None, borrow_time=None,
                 return_time=None, borrow_state=0, booking_state=0, create_time=None,
                 update_time=None, book_name=None, user_name=None):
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
        self.user_name = user_name

    @property
    def is_loan(self):
        return self.borrow_state == 1

    @property
    def is_reservation(self):
        return self.borrow_state == 0 and self.return_time is None and self.booking_state > 0

    @property
    def is_returned(self):
        return not self.is_loan and not self.is_reservation and self.return_time is not None

    @property
    def status_text(self):
        if self.is_loan:
            return "Borrowed"
        if self.is_reservation:
            return f"Reserved (queue #{self.booking_state})"
        return "Returned"

    def due_date(self, loan_days):
        borrowed = parse_date(self.borrow_time)
        if borrowed is None:
            return None
        return borrowed + timedelta(days=loan_days)

    def is_overdue(self, loan_days):
        if not self.is_loan:
            return False
        due = self.due_date(loan_days)
        return due is not None and date.today() > due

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
            borrow_state=row.get("BorrowState", 0),
            booking_state=row.get("BookingState", 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            book_name=row.get("BookName"),
            user_name=row.get("UserName"),
        )
