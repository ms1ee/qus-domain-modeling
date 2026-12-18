"""Circulation record domain model (rows of the user_book table)."""
from dataclasses import dataclass


@dataclass
class CirculationRecord:
    recordId: int | None = None
    studentId: str | None = None
    bookId: str | None = None
    borrowTime: str | None = None
    returnTime: str | None = None
    borrowState: bool = False
    bookingState: int = 0
    createTime: str | None = None
    updateTime: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            recordId=row.get("RecordId"),
            studentId=row.get("StudentId"),
            bookId=row.get("BookId"),
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=int(row.get("BorrowState") or 0) == 1,
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
