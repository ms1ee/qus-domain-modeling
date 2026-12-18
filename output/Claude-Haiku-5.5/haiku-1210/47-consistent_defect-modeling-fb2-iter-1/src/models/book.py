"""Book domain model (mirrors the `book` table)."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    book_name: str
    book_id: str
    auth: str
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
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            auth=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_bookinged=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
