"""Domain entities mapped from database rows."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    studentId: str
    name: str
    password: str
    isAdmin: int = 0
    tel: Optional[str] = None
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            studentId=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            isAdmin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )

    @property
    def role_name(self):
        return "Administrator" if self.isAdmin else "Regular user"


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
    def from_row(cls, row):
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
class UserBook:
    studentId: str
    bookId: str
    borrowTime: Optional[str]
    returnTime: Optional[str]
    borrowState: bool
    bookingState: int
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            studentId=row["StudentId"],
            bookId=row["BookId"],
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=bool(row.get("BorrowState")),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
