"""Domain entities mapped from database rows."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from config.settings import LOAN_PERIOD_DAYS


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: int
    tel: Optional[str]
    create_time: Optional[str]
    update_time: Optional[str]

    @property
    def is_administrator(self) -> bool:
        return int(self.is_admin or 0) == 1

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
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
    num_bookinged: int
    create_time: Optional[str]
    update_time: Optional[str]

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row.get("BookName"),
            book_id=row.get("BookId"),
            auth=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_bookinged=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Loan:
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: bool
    booking_state: int
    create_time: Optional[str]
    update_time: Optional[str]

    @classmethod
    def from_row(cls, row: dict) -> "Loan":
        return cls(
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0) == 1,
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


def circulation_entry(row: dict) -> dict:
    """Convert a user_book (joined) row into a presentation-friendly dictionary."""
    borrowed = int(row.get("BorrowState") or 0) == 1
    queue_position = int(row.get("BookingState") or 0)
    borrow_time = row.get("BorrowTime")
    due_date = None
    overdue = False
    if borrowed and borrow_time:
        try:
            due = date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
            due_date = due.isoformat()
            overdue = date.today() > due
        except ValueError:
            due_date = None
    return {
        "student_id": row.get("StudentId"),
        "name": row.get("Name"),
        "book_id": row.get("BookId"),
        "book_name": row.get("BookName"),
        "borrow_time": borrow_time,
        "return_time": row.get("ReturnTime"),
        "due_date": due_date,
        "overdue": overdue,
        "borrowed": borrowed,
        "queue_position": queue_position,
    }
