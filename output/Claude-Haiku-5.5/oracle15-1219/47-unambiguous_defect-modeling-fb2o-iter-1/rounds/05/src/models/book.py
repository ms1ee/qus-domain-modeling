"""Book domain model (maps to the `book` table)."""
from dataclasses import dataclass


@dataclass
class Book:
    book_id: str
    book_name: str
    author: str
    category: str | None
    publisher: str | None
    publish_time: str | None
    num_storage: int
    num_can_borrow: int
    num_booking: int
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row["BookId"],
            book_name=row["BookName"],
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
