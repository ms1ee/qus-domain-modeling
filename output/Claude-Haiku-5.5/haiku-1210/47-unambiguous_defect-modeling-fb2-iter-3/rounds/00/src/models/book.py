"""Book domain model (table `book`)."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    bookId: Optional[str] = None
    bookName: Optional[str] = None
    author: Optional[str] = None
    category: Optional[str] = None
    publisher: Optional[str] = None
    publishTime: Optional[str] = None
    numStorage: int = 0
    numCanBorrow: int = 0
    numBookinged: int = 0
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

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
            numBookinged=int(row.get("NumBookinged") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
