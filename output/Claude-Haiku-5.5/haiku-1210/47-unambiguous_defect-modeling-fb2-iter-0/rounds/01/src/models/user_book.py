"""Circulation record entity (user_book table)."""
from datetime import date, timedelta


def parse_date(value):
    """Parse a stored YYYY-MM-DD string into a date, or return None."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


class UserBook:
    """A loan or reservation record linking a user and a book."""

    def __init__(self, student_id, book_id, borrow_time=None, return_time=None,
                 borrow_state=0, booking_state=0, create_time=None, update_time=None,
                 book_name=None, author=None):
        self.student_id = student_id
        self.book_id = book_id
        self.borrow_time = borrow_time
        self.return_time = return_time
        self.borrow_state = int(borrow_state or 0)
        self.booking_state = int(booking_state or 0)
        self.create_time = create_time
        self.update_time = update_time
        self.book_name = book_name
        self.author = author

    @classmethod
    def from_row(cls, row):
        keys = row.keys()
        return cls(
            row["StudentId"],
            row["BookId"],
            row["BorrowTime"],
            row["ReturnTime"],
            row["BorrowState"],
            row["BookingState"],
            row["CreateTime"] if "CreateTime" in keys else None,
            row["UpdateTime"] if "UpdateTime" in keys else None,
            row["BookName"] if "BookName" in keys else None,
            row["Auth"] if "Auth" in keys else None,
        )

    @property
    def is_borrowed(self) -> bool:
        return self.borrow_state == 1

    @property
    def is_reserved(self) -> bool:
        return self.booking_state > 0

    def due_date(self, loan_days: int):
        borrow = parse_date(self.borrow_time)
        return borrow + timedelta(days=loan_days) if borrow else None

    def is_overdue(self, loan_days: int, today=None) -> bool:
        if not self.is_borrowed:
            return False
        due = self.due_date(loan_days)
        if due is None:
            return False
        return (today or date.today()) > due
