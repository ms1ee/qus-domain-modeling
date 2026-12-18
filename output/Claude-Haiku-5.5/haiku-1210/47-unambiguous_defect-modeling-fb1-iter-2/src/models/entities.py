"""Entity classes mirroring the database tables.

Attributes are available in snake_case (primary) and in the camelCase names used by the
domain model (aliases), e.g. user.studentId, book.numStorage, userBook.borrowState.
"""
from dataclasses import dataclass
from typing import Optional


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

    # camelCase aliases (domain model names)
    @property
    def studentId(self) -> str:
        return self.student_id

    @property
    def isAdmin(self) -> int:
        return int(self.is_admin or 0)

    @property
    def createTime(self) -> Optional[str]:
        return self.create_time

    @property
    def updateTime(self) -> Optional[str]:
        return self.update_time

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=str(row.get("StudentId", "")),
            name=row.get("Name", "") or "",
            password=row.get("Password", "") or "",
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
    num_bookinged: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    # camelCase / column-name aliases
    @property
    def bookId(self) -> str:
        return self.book_id

    @property
    def bookName(self) -> str:
        return self.book_name

    @property
    def auth(self) -> str:
        return self.author

    @property
    def publishTime(self) -> Optional[str]:
        return self.publish_time

    @property
    def numStorage(self) -> int:
        return self.num_storage

    @property
    def numCanBorrow(self) -> int:
        return self.num_can_borrow

    @property
    def numBookinged(self) -> int:
        return self.num_bookinged

    @property
    def createTime(self) -> Optional[str]:
        return self.create_time

    @property
    def updateTime(self) -> Optional[str]:
        return self.update_time

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_id=str(row.get("BookId", "")),
            book_name=row.get("BookName", "") or "",
            author=row.get("Auth", "") or "",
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
class UserBook:
    student_id: str
    book_id: str
    borrow_time: Optional[str] = None
    return_time: Optional[str] = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    # camelCase aliases (domain model names)
    @property
    def studentId(self) -> str:
        return self.student_id

    @property
    def bookId(self) -> str:
        return self.book_id

    @property
    def borrowTime(self) -> Optional[str]:
        return self.borrow_time

    @property
    def returnTime(self) -> Optional[str]:
        return self.return_time

    @property
    def borrowState(self) -> bool:
        return self.borrow_state

    @property
    def bookingState(self) -> int:
        return self.booking_state

    @property
    def createTime(self) -> Optional[str]:
        return self.create_time

    @property
    def updateTime(self) -> Optional[str]:
        return self.update_time

    @classmethod
    def from_row(cls, row: dict) -> "UserBook":
        return cls(
            student_id=str(row.get("StudentId", "")),
            book_id=str(row.get("BookId", "")),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=int(row.get("BorrowState") or 0) == 1,
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
