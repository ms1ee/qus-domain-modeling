"""Book domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    book_name: str
    book_id: str
    auth: str
    category: Optional[str]
    publisher: Optional[str]
    publish_time: Optional[str]
    num_storage: int
    num_can_borrow: int
    num_bookinged: int
    create_time: Optional[str]
    update_time: Optional[str]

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
