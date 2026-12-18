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
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None
    book_key: Optional[int] = None

    @property
    def num_on_loan(self):
        return self.num_storage - self.num_can_borrow

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row["BookId"],
            title=row["BookName"],
            author=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
            book_key=row.get("BookKey"),
        )
