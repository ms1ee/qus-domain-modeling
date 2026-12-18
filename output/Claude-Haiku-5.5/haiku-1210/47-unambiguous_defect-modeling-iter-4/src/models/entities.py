"""Domain entities mirroring the database tables."""
from dataclasses import dataclass
from typing import Optional


def _to_int(value, default=0) -> int:
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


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
    def from_row(cls, row: dict) -> "User":
        return cls(
            studentId=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            isAdmin=_to_int(row.get("IsAdmin")),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )


@dataclass
class Book:
    bookId: str
    bookName: str
    author: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publishTime: Optional[str] = None
    numStorage: int = 0
    numCanBorrow: int = 0
    numBooked: int = 0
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
            numStorage=_to_int(row.get("NumStorage")),
            numCanBorrow=_to_int(row.get("NumCanBorrow")),
            numBooked=_to_int(row.get("NumBookinged")),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )


@dataclass
class UserBook:
    studentId: str
    bookId: str
    borrowTime: Optional[str]
    returnTime: Optional[str] = None
    borrowState: bool = False
    bookingState: int = 0
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "UserBook":
        return cls(
            studentId=row["StudentId"],
            bookId=row["BookId"],
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=_to_int(row.get("BorrowState")) == 1,
            bookingState=_to_int(row.get("BookingState")),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
