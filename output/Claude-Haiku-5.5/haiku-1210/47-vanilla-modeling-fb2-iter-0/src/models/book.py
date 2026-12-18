"""Book domain model."""
from dataclasses import dataclass


@dataclass
class Book:
    book_id: str
    book_name: str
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
            book_id=row.get("BookId"),
            book_name=row.get("BookName"),
            author=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def on_loan(self):
        return max(self.num_storage - self.num_can_borrow, 0)

    def to_dict(self):
        return {
            "BookId": self.book_id,
            "BookName": self.book_name,
            "Auth": self.author,
            "Category": self.category,
            "Publisher": self.publisher,
            "PublishTime": self.publish_time,
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_booked,
            "CreateTime": self.create_time,
            "UpdateTime": self.update_time,
        }
