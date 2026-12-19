"""Domain entities mapped from database rows."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class User:
    studentId: str
    name: str = ""
    password: str = field(default="", repr=False)
    isAdmin: int = 0
    tel: Optional[str] = None
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def is_admin(self) -> bool:
        return int(self.isAdmin or 0) == 1

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            studentId=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            isAdmin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )


@dataclass
class Book:
    bookId: str
    bookName: str = ""
    author: str = ""
    category: Optional[str] = None
    publisher: Optional[str] = None
    publishTime: Optional[str] = None
    numStorage: int = 0
    numCanBorrow: int = 0
    numBookinged: int = 0
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            bookId=row.get("BookId"),
            bookName=row.get("BookName"),
            author=row.get("Auth"),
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
    borrowTime: Optional[str] = None
    returnTime: Optional[str] = None
    borrowState: int = 0
    bookingState: int = 0
    createTime: Optional[str] = None
    updateTime: Optional[str] = None
    recordId: Optional[int] = None

    @classmethod
    def from_row(cls, row: dict) -> "CirculationRecord":
        return cls(
            studentId=row.get("StudentId"),
            bookId=row.get("BookId"),
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=int(row.get("BorrowState") or 0),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
            recordId=row.get("RecordId"),
        )
