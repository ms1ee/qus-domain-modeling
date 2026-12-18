"""Book domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    """Book information together with its inventory counters."""

    book_name: str
    book_id: str
    author: str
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
        """Build a Book from a database row dictionary."""
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            author=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_bookinged=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def borrowed_count(self):
        """Number of copies currently on loan."""
        return self.num_storage - self.num_can_borrow

    def is_low_stock(self, threshold=3):
        return self.num_storage < threshold

    def to_export_dict(self):
        """Dictionary used for JSON export (PRD column names)."""
        return {
            "BookName": self.book_name,
            "BookId": self.book_id,
            "Auth": self.author,
            "Category": self.category,
            "Publisher": self.publisher,
            "PublishTime": self.publish_time,
            "NumStorage": self.num_storage,
        }
