"""Domain entities built from database rows (attribute names follow the domain model)."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    studentId: str
    name: str
    password: str
    isAdmin: int
    tel: Optional[str]
    createTime: Optional[str]
    updateTime: Optional[str]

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
    def is_admin(self):
        return self.isAdmin == 1

    @property
    def role_name(self):
        return "Administrator" if self.is_admin else "Regular user"


@dataclass
class Book:
    bookName: str
    bookId: str
    author: str
    category: Optional[str]
    publisher: Optional[str]
    publishTime: Optional[str]
    numStorage: int
    numCanBorrow: int
    numBookinged: int
    createTime: Optional[str]
    updateTime: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            bookName=row["BookName"],
            bookId=row["BookId"],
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
class Circulation:
    recordId: int
    studentId: str
    bookId: str
    borrowTime: Optional[str]
    returnTime: Optional[str]
    borrowState: bool
    bookingState: int
    createTime: Optional[str]
    updateTime: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            recordId=int(row["RecordId"]),
            studentId=row["StudentId"],
            bookId=row["BookId"],
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=bool(int(row.get("BorrowState") or 0)),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
