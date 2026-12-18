"""Domain entities built from database rows."""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional


def parse_date(value):
    """Convert a 'YYYY-MM-DD' string (or date/datetime) to a date, or None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _to_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


@dataclass
class User:
    studentId: str
    name: str
    password: str
    isAdmin: int = 0
    tel: Optional[str] = None
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def is_admin(self) -> bool:
        return _to_int(self.isAdmin) == 1

    @classmethod
    def from_row(cls, row) -> "User":
        return cls(
            studentId=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            isAdmin=_to_int(row["IsAdmin"]),
            tel=row["tel"],
            createTime=row["CreateTime"],
            updateTime=row["UpdateTime"],
        )


@dataclass
class Book:
    bookName: str
    bookId: str
    author: str
    category: Optional[str]
    publisher: Optional[str]
    publishTime: Optional[date]
    numStorage: int
    numCanBorrow: int
    numBooked: int
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row) -> "Book":
        return cls(
            bookName=row["BookName"],
            bookId=row["BookId"],
            author=row["Auth"],
            category=row["Category"],
            publisher=row["Publisher"],
            publishTime=parse_date(row["PublishTime"]),
            numStorage=_to_int(row["NumStorage"]),
            numCanBorrow=_to_int(row["NumCanBorrow"]),
            numBooked=_to_int(row["NumBookinged"]),
            createTime=row["CreateTime"],
            updateTime=row["UpdateTime"],
        )


@dataclass
class UserBook:
    studentId: str
    bookId: str
    borrowTime: Optional[date]
    returnTime: Optional[date]
    borrowState: bool
    bookingState: int
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row) -> "UserBook":
        return cls(
            studentId=row["StudentId"],
            bookId=row["BookId"],
            borrowTime=parse_date(row["BorrowTime"]),
            returnTime=parse_date(row["ReturnTime"]),
            borrowState=_to_int(row["BorrowState"]) == 1,
            bookingState=_to_int(row["BookingState"]),
            createTime=row["CreateTime"],
            updateTime=row["UpdateTime"],
        )
