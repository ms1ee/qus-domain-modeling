"""Book domain model."""
from dataclasses import dataclass


@dataclass
class Book:
    """A book catalogue entry with inventory counters."""

    title: str
    book_id: str
    author: str
    category: str | None = None
    publisher: str | None = None
    publish_time: str | None = None
    stock_quantity: int = 0
    available_quantity: int = 0
    reservation_count: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            title=str(row["BookName"]),
            book_id=str(row["BookId"]),
            author=str(row["Auth"]),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            stock_quantity=int(row.get("NumStorage") or 0),
            available_quantity=int(row.get("NumCanBorrow") or 0),
            reservation_count=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
