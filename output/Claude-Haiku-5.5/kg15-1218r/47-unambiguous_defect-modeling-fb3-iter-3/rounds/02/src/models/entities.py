"""Domain entities: User, Book and Loan (circulation record)."""

from dataclasses import dataclass


@dataclass
class User:
    studentId: str = ""
    name: str = ""
    password: str = ""
    isAdmin: int = 0
    tel: str | None = None
    createTime: str | None = None
    updateTime: str | None = None

    @property
    def is_admin(self) -> bool:
        return int(self.isAdmin or 0) == 1

    @property
    def role(self) -> str:
        return "Administrator" if self.is_admin else "Regular User"

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            studentId=row.get("StudentId") or "",
            name=row.get("Name") or "",
            password=row.get("Password") or "",
            isAdmin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )


@dataclass
class Book:
    bookName: str = ""
    bookId: str = ""
    author: str = ""
    category: str | None = None
    publisher: str | None = None
    publishTime: str | None = None
    numStorage: int = 0
    numCanBorrow: int = 0
    numBooked: int = 0
    createTime: str | None = None
    updateTime: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            bookName=row.get("BookName") or "",
            bookId=row.get("BookId") or "",
            author=row.get("Auth") or "",
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publishTime=row.get("PublishTime"),
            numStorage=int(row.get("NumStorage") or 0),
            numCanBorrow=int(row.get("NumCanBorrow") or 0),
            numBooked=int(row.get("NumBookinged") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )


@dataclass
class Loan:
    studentId: str = ""
    bookId: str = ""
    borrowTime: str | None = None
    returnTime: str | None = None
    borrowState: bool = False
    bookingState: int = 0
    createTime: str | None = None
    updateTime: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "Loan":
        return cls(
            studentId=row.get("StudentId") or "",
            bookId=row.get("BookId") or "",
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=bool(int(row.get("BorrowState") or 0)),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
