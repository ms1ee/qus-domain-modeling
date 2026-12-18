"""Domain entities mapped from database rows."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

from config.settings import LOAN_PERIOD_DAYS


@dataclass
class User:
    student_id: str
    name: str
    password: str  # MD5 hash only, never plaintext
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def is_administrator(self) -> bool:
        return int(self.is_admin or 0) == 1

    @property
    def role_name(self) -> str:
        return "Administrator" if self.is_administrator else "Regular user"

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
    book_name: str
    book_id: str
    auth: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_bookinged: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def num_on_loan(self) -> int:
        return max(0, self.num_storage - self.num_can_borrow)

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            auth=row["Auth"],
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
class CirculationRecord:
    student_id: str
    book_id: str
    borrow_time: Optional[str] = None
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    book_name: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "CirculationRecord":
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0) == 1,
            booking_state=int(row.get("BookingState") or 0),
            book_name=row.get("BookName"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def due_date(self) -> Optional[date]:
        if not self.borrow_time:
            return None
        try:
            start = datetime.strptime(str(self.borrow_time), "%Y-%m-%d").date()
        except ValueError:
            return None
        return start + timedelta(days=LOAN_PERIOD_DAYS)

    def is_overdue(self, today=None) -> bool:
        due = self.due_date()
        if not self.borrow_state or due is None:
            return False
        return (today or date.today()) > due

    @property
    def status(self) -> str:
        if self.borrow_state:
            return "Overdue" if self.is_overdue() else "Borrowed"
        if self.booking_state > 0:
            return f"Reserved (queue {self.booking_state})"
        return "Returned"
