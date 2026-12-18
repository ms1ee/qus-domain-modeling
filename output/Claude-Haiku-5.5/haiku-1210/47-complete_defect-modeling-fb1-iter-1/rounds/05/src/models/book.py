"""Book domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    book_name: str
    book_id: str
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
            book_name=row.get("BookName"),
            book_id=row.get("BookId"),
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

    # camelCase aliases matching the domain model
    @property
    def bookName(self):
        return self.book_name

    @property
    def bookId(self):
        return self.book_id

    @property
    def publishTime(self):
        return self.publish_time

    @property
    def numStorage(self):
        return self.num_storage

    @property
    def numCanBorrow(self):
        return self.num_can_borrow

    @property
    def numBookinged(self):
        return self.num_booked

    @property
    def numBooked(self):
        return self.num_booked

    @property
    def createTime(self):
        return self.create_time

    @property
    def updateTime(self):
        return self.update_time
