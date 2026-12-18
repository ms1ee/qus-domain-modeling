"""Entity classes mapped from database rows."""
from dataclasses import dataclass
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS


@dataclass
class User:
    student_id: str
    name: str
    password_hash: str
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def role_name(self):
        return "Administrator" if self.is_admin else "Regular User"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password_hash=row.get("Password"),
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Book:
    book_name: str
    book_id: str
    author: str
    category: str | None = None
    publisher: str | None = None
    publish_time: str | None = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booking: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @property
    def on_loan(self):
        return self.num_storage - self.num_can_borrow

    @classmethod
    def from_row(cls, row):
        return cls(
            book_name=row.get("BookName"),
            book_id=row.get("BookId"),
            author=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booking=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Loan:
    student_id: str
    book_id: str
    borrow_time: str | None = None
    return_time: str | None = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: str | None = None
    update_time: str | None = None
    book_name: str | None = None
    borrower_name: str | None = None

    @property
    def due_date(self):
        try:
            return (date.fromisoformat(str(self.borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        except (TypeError, ValueError):
            return None

    @property
    def is_overdue(self):
        if not self.borrow_state or self.due_date is None:
            return False
        return date.today().isoformat() > self.due_date

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(int(row.get("BorrowState") or 0)),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            book_name=row.get("BookName"),
            borrower_name=row.get("Name"),
        )


@dataclass
class Reservation:
    student_id: str
    book_id: str
    queue_number: int
    reservation_time: str | None = None
    book_name: str | None = None
    borrower_name: str | None = None

    @classmethod
    def from_loan(cls, loan):
        return cls(
            student_id=loan.student_id,
            book_id=loan.book_id,
            queue_number=loan.booking_state,
            reservation_time=loan.update_time or loan.create_time or loan.borrow_time,
            book_name=loan.book_name,
            borrower_name=loan.borrower_name,
        )
