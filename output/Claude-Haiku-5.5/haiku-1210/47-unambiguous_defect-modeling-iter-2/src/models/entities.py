"""Domain entity classes mapped from database rows."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from config import settings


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
    def role_name(self) -> str:
        return "Administrator" if self.is_administrator else "Regular User"

    @classmethod
    def from_row(cls, row: dict) -> "User":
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
    book_id: str
    book_name: str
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
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_id=row["BookId"],
            book_name=row["BookName"],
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
class CirculationRecord:
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None
    book_name: str = ""

    @classmethod
    def from_row(cls, row: dict) -> "CirculationRecord":
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            book_name=row.get("BookName") or "",
        )

    @property
    def due_date(self) -> Optional[str]:
        if not self.borrow_time:
            return None
        try:
            start = date.fromisoformat(str(self.borrow_time)[:10])
        except ValueError:
            return None
        return (start + timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()

    @property
    def is_overdue(self) -> bool:
        due = self.due_date
        return bool(self.borrow_state and due and date.today().isoformat() > due)

    @property
    def status(self) -> str:
        if self.booking_state > 0:
            return f"Reserved (queue {self.booking_state})"
        if self.borrow_state:
            return "Overdue" if self.is_overdue else "Borrowed"
        return "Returned"
