"""Book domain model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    """A book title with its inventory counters."""

    book_name: str
    book_id: str
    auth: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row) -> "Book":
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            auth=row["Auth"],
            category=row["Category"],
            publisher=row["Publisher"],
            publish_time=row["PublishTime"],
            num_storage=int(row["NumStorage"] or 0),
            num_can_borrow=int(row["NumCanBorrow"] or 0),
            num_booked=int(row["NumBookinged"] or 0),
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )
