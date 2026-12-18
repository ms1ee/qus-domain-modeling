"""Circulation record entity (one row of the user_book table)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Optional

from config.settings import LOAN_PERIOD_DAYS


def parse_date(value: Any) -> Optional[date]:
    """Parse a stored YYYY-MM-DD value. Returns None when empty or invalid."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


@dataclass
class CirculationRecord:
    recordId: int
    studentId: str
    bookId: str
    borrowTime: str
    returnTime: Optional[str]
    borrowState: bool      # True: currently borrowed
    bookingState: int      # 0: not reserved, >0: reservation queue position
    createTime: Optional[str] = None
    updateTime: Optional[str] = None
    title: Optional[str] = None

    @property
    def due_date(self) -> Optional[date]:
        if not self.borrowState:
            return None
        borrowed_on = parse_date(self.borrowTime)
        if borrowed_on is None:
            return None
        return borrowed_on + timedelta(days=LOAN_PERIOD_DAYS)

    def is_overdue(self, today: Optional[date] = None) -> bool:
        due = self.due_date
        if due is None:
            return False
        return (today or date.today()) > due

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "CirculationRecord":
        return cls(
            recordId=int(row["RecordId"]),
            studentId=row["StudentId"],
            bookId=row["BookId"],
            borrowTime=str(row["BorrowTime"]),
            returnTime=row.get("ReturnTime"),
            borrowState=bool(row.get("BorrowState")),
            bookingState=int(row.get("BookingState") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
            title=row.get("BookName"),
        )
