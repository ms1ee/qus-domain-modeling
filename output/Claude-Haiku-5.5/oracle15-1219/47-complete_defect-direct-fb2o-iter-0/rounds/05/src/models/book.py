"""Book data model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    book_name: str
    book_id: str
    auth: str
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
            book_name=row.get("BookName") or "",
            book_id=row.get("BookId"),
            auth=row.get("Auth") or "",
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self):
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
