"""Book domain model."""
from dataclasses import dataclass


@dataclass
class Book:
    book_name: str
    book_id: str
    auth: str
    category: str | None = None
    publisher: str | None = None
    publish_time: str | None = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_bookinged: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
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

    def to_row(self) -> dict:
        """Return the book as a dict keyed by database column names (for table display)."""
        return {
            "BookId": self.book_id,
            "BookName": self.book_name,
            "Auth": self.auth,
            "Category": self.category or "",
            "Publisher": self.publisher or "",
            "PublishTime": self.publish_time or "",
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_bookinged,
        }
