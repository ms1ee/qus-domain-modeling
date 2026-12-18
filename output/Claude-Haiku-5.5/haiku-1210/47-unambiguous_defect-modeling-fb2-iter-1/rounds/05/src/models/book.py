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
    num_storage: int = 0        # total copies owned
    num_can_borrow: int = 0     # copies currently available on the shelf
    num_booked: int = 0         # number of active reservations
    create_time: str | None = None
    update_time: str | None = None

    @property
    def on_loan(self) -> int:
        return max(self.num_storage - self.num_can_borrow, 0)

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row["BookName"],
            book_id=str(row["BookId"]),
            auth=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self) -> dict:
        return {
            "BookName": self.book_name,
            "BookId": self.book_id,
            "Auth": self.auth,
            "Category": self.category,
            "Publisher": self.publisher,
            "PublishTime": self.publish_time,
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_booked,
        }
