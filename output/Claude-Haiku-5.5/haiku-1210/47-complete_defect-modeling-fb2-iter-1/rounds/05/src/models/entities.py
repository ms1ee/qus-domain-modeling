"""Plain data objects built from database rows."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password_hash: str
    is_admin: bool
    tel: Optional[str]
    create_time: Optional[str]
    update_time: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password_hash=row["Password"],
            is_admin=bool(row["IsAdmin"]),
            tel=row["tel"],
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )


@dataclass
class Book:
    book_id: str
    book_name: str
    author: str
    category: Optional[str]
    publisher: Optional[str]
    publish_time: Optional[str]
    num_storage: int
    num_can_borrow: int
    num_booked: int
    create_time: Optional[str]
    update_time: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row["BookId"],
            book_name=row["BookName"],
            author=row["Auth"],
            category=row["Category"],
            publisher=row["Publisher"],
            publish_time=row["PublishTime"],
            num_storage=row["NumStorage"] or 0,
            num_can_borrow=row["NumCanBorrow"] or 0,
            num_booked=row["NumBookinged"] or 0,
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )


@dataclass
class Loan:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: Optional[str]
    borrow_state: bool
    booking_state: int

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row["RecordId"],
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row["ReturnTime"],
            borrow_state=bool(row["BorrowState"]),
            booking_state=row["BookingState"] or 0,
        )


@dataclass
class Reservation:
    reservation_id: int
    student_id: str
    book_id: str
    queue_position: int
    reservation_time: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            reservation_id=row["RecordId"],
            student_id=row["StudentId"],
            book_id=row["BookId"],
            queue_position=row["BookingState"] or 0,
            reservation_time=row["CreateTime"],
        )
