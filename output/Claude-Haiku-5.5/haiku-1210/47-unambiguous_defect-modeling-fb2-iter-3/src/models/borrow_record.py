"""Circulation record model (table `user_book`)."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class BorrowRecord:
    studentId: Optional[str] = None
    bookId: Optional[str] = None
    borrowTime: Optional[str] = None
    returnTime: Optional[str] = None
    borrowState: bool = False
    bookingState: int = 0
    createTime: Optional[str] = None
    updateTime: Optional[str] = None
    bookName: Optional[str] = None
    author: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            studentId=row.get("StudentId"),
            bookId=row.get("BookId"),
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=bool(int(row.get("BorrowState") or 0)),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
            bookName=row.get("BookName"),
            author=row.get("Auth"),
        )
