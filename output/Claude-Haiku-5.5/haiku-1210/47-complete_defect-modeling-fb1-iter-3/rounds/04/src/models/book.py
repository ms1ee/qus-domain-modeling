"""Book domain model."""
from dataclasses import dataclass


@dataclass
class Book:
    bookId: str
    bookName: str
    author: str
    category: str | None = None
    publisher: str | None = None
    publishTime: str | None = None
    numStorage: int = 0
    numCanBorrow: int = 0
    numBooked: int = 0
    createTime: str | None = None
    updateTime: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            bookId=row.get("BookId"),
            bookName=row.get("BookName"),
            author=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publishTime=row.get("PublishTime"),
            numStorage=int(row.get("NumStorage") or 0),
            numCanBorrow=int(row.get("NumCanBorrow") or 0),
            numBooked=int(row.get("NumBookinged") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
