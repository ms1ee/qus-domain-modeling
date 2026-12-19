"""Domain entities mapped from database rows."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    """A library user account."""
    student_id: str
    name: str
    password: str
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def is_administrator(self):
        return bool(self.is_admin)

    @property
    def role_name(self):
        return "Administrator" if self.is_administrator else "Regular User"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Book:
    """A book record in the catalogue."""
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

    @classmethod
    def from_row(cls, row):
        return cls(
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


@dataclass
class Circulation:
    """A circulation record (loan, return or reservation)."""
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
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
        )
