"""Circulation record domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class CirculationRecord:
    recordId: int
    studentId: str
    bookId: str
    borrowTime: str
    returnTime: Optional[str] = None
    borrowState: bool = False
    bookingState: int = 0
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            recordId=row["RecordId"],
            studentId=row["StudentId"],
            bookId=row["BookId"],
            borrowTime=row["BorrowTime"],
            returnTime=row.get("ReturnTime"),
            borrowState=bool(row["BorrowState"]),
            bookingState=int(row["BookingState"] or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
