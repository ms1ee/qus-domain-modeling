"""Book domain model."""

from dataclasses import dataclass
from typing import Optional


def _text(value):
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
    num_booking: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def on_loan(self):
        return self.num_storage - self.num_can_borrow

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=str(row.get("BookId")),
            book_name=row.get("BookName") or "",
            author=row.get("Auth") or "",
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=_text(row.get("PublishTime")),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booking=int(row.get("NumBookinged") or 0),
            create_time=_text(row.get("CreateTime")),
            update_time=_text(row.get("UpdateTime")),
        )

    def to_dict(self):
        return {
            "BookId": self.book_id,
            "BookName": self.book_name,
            "Auth": self.author,
            "Category": self.category or "",
            "Publisher": self.publisher or "",
            "PublishTime": self.publish_time or "",
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_booking,
        }
