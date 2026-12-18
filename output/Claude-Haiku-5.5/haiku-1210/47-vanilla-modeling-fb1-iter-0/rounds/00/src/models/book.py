"""Book model mapped to the `book` table."""
from dataclasses import dataclass
from typing import Optional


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
    num_booked: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_id=row["BookId"],
            book_name=row["BookName"],
            author=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_row(self) -> dict:
        return {
            "BookId": self.book_id,
            "BookName": self.book_name,
            "Auth": self.author,
            "Category": self.category or "-",
            "Publisher": self.publisher or "-",
            "PublishTime": self.publish_time or "-",
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_booked,
        }
