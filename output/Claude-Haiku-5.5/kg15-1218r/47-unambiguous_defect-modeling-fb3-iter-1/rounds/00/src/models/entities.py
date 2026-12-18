"""Entity classes mapped from database rows."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password_hash: str
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def is_administrator(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self) -> str:
        return "Administrator" if self.is_administrator else "Regular User"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password_hash=row["Password"],
            is_admin=int(row["IsAdmin"] or 0),
            tel=row["tel"],
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )


@dataclass
class Book:
    book_id: str
    book_name: str
    auth: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def author(self) -> str:
        return self.auth

    @property
    def on_loan(self) -> int:
        return self.num_storage - self.num_can_borrow

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row["BookId"],
            book_name=row["BookName"],
            auth=row["Auth"],
            category=row["Category"],
            publisher=row["Publisher"],
            publish_time=row["PublishTime"],
            num_storage=int(row["NumStorage"] or 0),
            num_can_borrow=int(row["NumCanBorrow"] or 0),
            num_booked=int(row["NumBookinged"] or 0),
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )


@dataclass
class CirculationRecord:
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
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row["ReturnTime"],
            borrow_state=bool(row["BorrowState"]),
            booking_state=int(row["BookingState"] or 0),
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )
