"""Book domain model."""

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
    num_bookinged: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        data = dict(row)
        return cls(
            book_id=data["BookId"],
            book_name=data["BookName"],
            author=data["Auth"],
            category=data.get("Category"),
            publisher=data.get("Publisher"),
            publish_time=data.get("PublishTime"),
            num_storage=int(data.get("NumStorage") or 0),
            num_can_borrow=int(data.get("NumCanBorrow") or 0),
            num_bookinged=int(data.get("NumBookinged") or 0),
            create_time=data.get("CreateTime"),
            update_time=data.get("UpdateTime"),
        )
