"""Data entities mirroring the database tables and the domain model."""
from dataclasses import dataclass
from datetime import date
from typing import Optional

from config import settings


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
        return bool(self.isAdmin)

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            studentId=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            isAdmin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )


@dataclass
class Book:
    bookId: str
    bookName: str
    author: str
    category: Optional[str]
    publisher: Optional[str]
    publishTime: Optional[str]
    numStorage: int
    numCanBorrow: int
    numBookinged: int
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            bookId=row["BookId"],
            bookName=row["BookName"],
            author=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publishTime=row.get("PublishTime"),
            numStorage=int(row.get("NumStorage") or 0),
            numCanBorrow=int(row.get("NumCanBorrow") or 0),
            numBookinged=int(row.get("NumBookinged") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )


@dataclass
class CirculationRecord:
    studentId: str
    bookId: str
    borrowTime: Optional[str]
    returnTime: Optional[str]
    borrowState: bool
    bookingState: int
    createTime: Optional[str] = None
    updateTime: Optional[str] = None
    bookName: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "CirculationRecord":
        return cls(
            studentId=row["StudentId"],
            bookId=row["BookId"],
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=bool(row.get("BorrowState")),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
            bookName=row.get("BookName"),
        )

    def is_overdue(self) -> bool:
        """True if the loan is still open and older than the loan period."""
        if not self.borrowState or not self.borrowTime:
            return False
        borrowed = date.fromisoformat(str(self.borrowTime)[:10])
        return (date.today() - borrowed).days > settings.LOAN_PERIOD_DAYS


@dataclass
class Reservation:
    queuePosition: int
    reservationTime: Optional[str]
    studentId: str
    bookId: str


@dataclass
class SystemLog:
    logId: int
    timestamp: str
    level: str
    operation: str
    message: str
