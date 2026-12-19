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
    def is_administrator(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_label(self) -> str:
        return "Administrator" if self.is_administrator else "Regular user"

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=str(row.get("StudentId") or ""),
            name=row.get("Name") or "",
            password=row.get("Password") or "",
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
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def num_on_loan(self) -> int:
        return max(self.num_storage - self.num_can_borrow, 0)

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row.get("BookName") or "",
            book_id=str(row.get("BookId") or ""),
            author=row.get("Auth") or "",
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Circulation:
    id: int
    student_id: str
    book_id: str
    borrow_time: Optional[str] = None
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Circulation":
        return cls(
            id=int(row.get("id") or 0),
            student_id=str(row.get("StudentId") or ""),
            book_id=str(row.get("BookId") or ""),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0) == 1,
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
