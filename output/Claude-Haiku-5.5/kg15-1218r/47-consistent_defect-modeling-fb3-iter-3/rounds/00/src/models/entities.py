"""Domain entities mapped from database rows."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def role_name(self):
        return "Administrator" if self.is_admin == 1 else "Regular User"


@dataclass
class Book:
    book_id: str
    title: str
    author: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None


@dataclass
class CirculationRecord:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: int
    booking_state: int
    create_time: Optional[str] = None
    update_time: Optional[str] = None


def user_from_row(row):
    return User(
        student_id=row["StudentId"],
        name=row["Name"],
        password=row["Password"],
        is_admin=int(row.get("IsAdmin") or 0),
        tel=row.get("tel"),
        create_time=row.get("CreateTime"),
        update_time=row.get("UpdateTime"),
    )


def book_from_row(row):
    return Book(
        book_id=row["BookId"],
        title=row["BookName"],
        author=row["Auth"],
        category=row.get("Category"),
        publisher=row.get("Publisher"),
        publish_time=row.get("PublishTime"),
        num_storage=int(row.get("NumStorage") or 0),
        num_can_borrow=int(row.get("NumCanBorrow") or 0),
        num_booked=int(row.get("NumBookinged") or 0),
        create_time=row.get("CreateTime"),
        update_time=row.get("UpdateTime"),
    )


def record_from_row(row):
    return CirculationRecord(
        record_id=int(row["RecordId"]),
        student_id=row["StudentId"],
        book_id=row["BookId"],
        borrow_time=row.get("BorrowTime"),
        return_time=row.get("ReturnTime"),
        borrow_state=int(row.get("BorrowState") or 0),
        booking_state=int(row.get("BookingState") or 0),
        create_time=row.get("CreateTime"),
        update_time=row.get("UpdateTime"),
    )
