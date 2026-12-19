"""Domain entities mapped from database rows."""
from dataclasses import dataclass


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: bool = False
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=bool(row["IsAdmin"]),
            tel=row["tel"],
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )


@dataclass
class Book:
    book_id: str
    book_name: str
    auth: str
    category: str | None = None
    publisher: str | None = None
    publish_time: str | None = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row["BookId"],
            book_name=row["BookName"],
            auth=row["Auth"],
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
class Circulation:
    student_id: str
    book_id: str
    borrow_time: str
    return_time: str | None = None
    borrow_state: bool = True
    booking_state: int = 0
    create_time: str | None = None
    update_time: str | None = None
    record_id: int | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            record_id=row["id"],
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row["ReturnTime"],
            borrow_state=bool(row["BorrowState"]),
            booking_state=row["BookingState"] or 0,
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )
