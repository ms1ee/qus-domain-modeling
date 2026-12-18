"""Domain entities: User, Book, Loan and Reservation."""
from dataclasses import dataclass
from typing import Optional


def _as_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class User:
    student_id: str
    name: str
    password: str  # MD5 hash, never plaintext
    is_admin: bool
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId", ""),
            name=row.get("Name", ""),
            password=row.get("Password", ""),
            is_admin=bool(_as_int(row.get("IsAdmin"))),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Book:
    book_name: str
    book_id: str
    author: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booking: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            book_name=row.get("BookName", ""),
            book_id=row.get("BookId", ""),
            author=row.get("Auth", ""),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=_as_int(row.get("NumStorage")),
            num_can_borrow=_as_int(row.get("NumCanBorrow")),
            num_booking=_as_int(row.get("NumBookinged")),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Loan:
    loan_id: int
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: bool
    booking_state: int
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            loan_id=_as_int(row.get("LoanId")),
            student_id=row.get("StudentId", ""),
            book_id=row.get("BookId", ""),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(_as_int(row.get("BorrowState"))),
            booking_state=_as_int(row.get("BookingState")),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Reservation:
    student_id: str
    book_id: str
    queue_number: int
    reservation_time: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId", ""),
            book_id=row.get("BookId", ""),
            queue_number=_as_int(row.get("BookingState")),
            reservation_time=row.get("CreateTime"),
        )
