"""Book domain model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    """A catalogue entry with inventory counters."""

    book_id: str
    book_name: str
    author: str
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
            book_id=row["BookId"],
            book_name=row["BookName"],
            author=row["Auth"],
            category=row["Category"],
            publisher=row["Publisher"],
            publish_time=row["PublishTime"],
            num_storage=int(row["NumStorage"] or 0),
            num_can_borrow=int(row["NumCanBorrow"] or 0),
            num_booked=int(row["NumBookinged"] or 0),
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )

    def to_display(self) -> dict:
        return {
            "BookId": self.book_id,
            "BookName": self.book_name,
            "Author": self.author,
            "Category": self.category or "",
            "Publisher": self.publisher or "",
            "PublishTime": self.publish_time or "",
            "Stock": self.num_storage,
            "Available": self.num_can_borrow,
            "Reserved": self.num_booked,
        }
