"""Book domain object."""
from dataclasses import dataclass


@dataclass
class Book:
    book_name: str
    book_id: str
    author: str
    category: str | None = None
    publisher: str | None = None
    publish_time: str | None = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            book_name=str(row.get("BookName") or ""),
            book_id=str(row.get("BookId") or ""),
            author=str(row.get("Auth") or ""),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=str(row["PublishTime"]) if row.get("PublishTime") else None,
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
