"""Book entity (maps to the `book` table)."""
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

    @property
    def bookId(self):
        return self.book_id

    @property
    def bookName(self):
        return self.book_name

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
    def createTime(self):
        return self.create_time

    @property
    def updateTime(self):
        return self.update_time

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row.get("BookId"),
            book_name=row.get("BookName") or "",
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
