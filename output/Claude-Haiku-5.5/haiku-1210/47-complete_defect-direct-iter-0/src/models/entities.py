"""Data entities returned by the service layer."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

from config import settings

LOAN_SELECT_SQL = (
    "SELECT ub.*, b.BookName AS BookName "
    "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId"
)


def parse_date(text):
    """Parse a YYYY-MM-DD string (first 10 characters) into a date, or None."""
    if not text:
        return None
    try:
        return datetime.strptime(str(text)[:10], settings.DATE_FORMAT).date()
    except ValueError:
        return None


@dataclass
class User:
    student_id: str
    name: str
    password_hash: str
    is_admin: int
    tel: Optional[str]
    create_time: Optional[str]
    update_time: Optional[str]

    @property
    def is_administrator(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self) -> str:
        return "Administrator" if self.is_administrator else "Regular User"

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password_hash=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Book:
    book_name: str
    book_id: str
    auth: str
    category: Optional[str]
    publisher: Optional[str]
    publish_time: Optional[str]
    num_storage: int
    num_can_borrow: int
    num_booking: int
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            auth=row["Auth"],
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
class LoanRecord:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: int
    booking_state: int
    book_name: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "LoanRecord":
        return cls(
            record_id=int(row["RecordId"]),
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0),
            booking_state=int(row.get("BookingState") or 0),
            book_name=row.get("BookName"),
        )

    @property
    def is_active(self) -> bool:
        return self.borrow_state == 1

    @property
    def is_reservation(self) -> bool:
        return self.borrow_state == 0 and self.booking_state > 0

    @property
    def due_date(self) -> Optional[date]:
        borrowed = parse_date(self.borrow_time)
        if borrowed is None:
            return None
        return borrowed + timedelta(days=settings.LOAN_PERIOD_DAYS)

    @property
    def is_overdue(self) -> bool:
        due = self.due_date
        return self.is_active and due is not None and date.today() > due

    @property
    def status(self) -> str:
        if self.is_active:
            return "Overdue" if self.is_overdue else "Borrowed"
        if self.is_reservation:
            return f"Reserved (queue {self.booking_state})"
        return "Returned"
