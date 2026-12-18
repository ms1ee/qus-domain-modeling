"""Book domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    """A book title with inventory counters."""

    book_name: str
    book_id: str
    author: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booking: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def num_borrowed(self) -> int:
        return self.num_storage - self.num_can_borrow

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            author=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booking=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self) -> dict:
        return {
            "BookId": self.book_id,
            "BookName": self.book_name,
            "Auth": self.author,
            "Category": self.category,
            "Publisher": self.publisher,
            "PublishTime": self.publish_time,
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_booking,
        }
