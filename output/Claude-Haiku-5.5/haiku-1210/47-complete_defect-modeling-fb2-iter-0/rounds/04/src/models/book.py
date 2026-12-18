"""Book domain model."""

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
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row.get("BookName") or "",
            book_id=row.get("BookId") or "",
            author=row.get("Auth") or "",
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_export_dict(self) -> dict:
        return {
            "book_name": self.book_name,
            "book_id": self.book_id,
            "author": self.author,
            "category": self.category or "",
            "publisher": self.publisher or "",
            "publish_time": self.publish_time or "",
            "num_storage": self.num_storage,
            "num_can_borrow": self.num_can_borrow,
            "num_booked": self.num_booked,
        }
