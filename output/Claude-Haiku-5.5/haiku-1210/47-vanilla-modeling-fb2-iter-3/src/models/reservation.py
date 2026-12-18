"""Reservation (queue entry) domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Reservation:
    student_id: str
    book_id: str
    queue_number: int
    create_time: Optional[str] = None
    title: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Reservation":
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            queue_number=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            title=row.get("BookName"),
        )
