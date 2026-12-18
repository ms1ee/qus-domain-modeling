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
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=row.get("IsAdmin") or 0,
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Book:
    book_name: str
    book_id: str
    auth: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row.get("BookName"),
            book_id=row.get("BookId"),
            auth=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=row.get("NumStorage") or 0,
            num_can_borrow=row.get("NumCanBorrow") or 0,
            num_booked=row.get("NumBookinged") or 0,
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class CirculationRecord:
    record_id: int
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str] = None
    borrow_state: int = 0
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "CirculationRecord":
        return cls(
            record_id=row.get("RecordId"),
            student_id=row.get("StudentId"),
            book_id=row.get("BookId"),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=row.get("BorrowState") or 0,
            booking_state=row.get("BookingState") or 0,
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
