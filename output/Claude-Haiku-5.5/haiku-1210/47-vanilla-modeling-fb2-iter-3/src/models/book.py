"""Book domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    book_id: str
    title: str
    author: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    stock_quantity: int = 0
    available_quantity: int = 0
    reserved_quantity: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_id=row["BookId"],
            title=row["BookName"],
            author=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            stock_quantity=int(row.get("NumStorage") or 0),
            available_quantity=int(row.get("NumCanBorrow") or 0),
            reserved_quantity=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
