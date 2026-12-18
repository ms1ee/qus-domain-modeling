"""Circulation record (user_book) domain model."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class CirculationRecord:
    recordId: Optional[int]
    studentId: str
    bookId: str
    borrowTime: Optional[str]
    returnTime: Optional[str]
    borrowState: bool
    bookingState: int
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def is_borrowed(self) -> bool:
        return self.borrowState

    @property
    def is_reservation(self) -> bool:
        return (not self.borrowState) and self.bookingState > 0

    @classmethod
    def from_row(cls, row: dict) -> "CirculationRecord":
        return cls(
            recordId=row.get("RecordId"),
            studentId=row.get("StudentId"),
            bookId=row.get("BookId"),
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=bool(int(row.get("BorrowState") or 0)),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
