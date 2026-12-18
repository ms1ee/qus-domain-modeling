"""Book domain model."""
from dataclasses import dataclass
from typing import Optional


def _opt(row, key):
    value = row.get(key)
    return None if value is None else str(value)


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
    def from_row(cls, row):
        return cls(
            book_id=str(row["BookId"]),
            book_name=str(row["BookName"]),
            author=str(row["Auth"]),
            category=_opt(row, "Category"),
            publisher=_opt(row, "Publisher"),
            publish_time=_opt(row, "PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=_opt(row, "CreateTime"),
            update_time=_opt(row, "UpdateTime"),
        )
