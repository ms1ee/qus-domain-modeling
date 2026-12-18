"""Book domain object."""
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

    # camelCase aliases matching the domain model
    @property
    def bookName(self) -> str:
        return self.book_name

    @property
    def bookId(self) -> str:
        return self.book_id

    @property
    def auth(self) -> str:
        return self.author

    @property
    def publishTime(self) -> str | None:
        return self.publish_time

    @property
    def numStorage(self) -> int:
        return self.num_storage

    @property
    def numCanBorrow(self) -> int:
        return self.num_can_borrow

    @property
    def numBookinged(self) -> int:
        return self.num_booked

    @property
    def createTime(self) -> str | None:
        return self.create_time

    @property
    def updateTime(self) -> str | None:
        return self.update_time

    @classmethod
    def from_row(cls, row):
        return cls(
            book_name=str(row.get("BookName") or ""),
            book_id=str(row.get("BookId") or ""),
            author=str(row.get("Auth") or ""),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=str(row["PublishTime"]) if row.get("PublishTime") else None,
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
