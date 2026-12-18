"""Book domain model (table: book)."""

from dataclasses import dataclass


@dataclass
class Book:
    bookName: str
    bookId: str
    author: str
    category: str | None = None
    publisher: str | None = None
    publishTime: str | None = None
    numStorage: int = 0
    numCanBorrow: int = 0
    numBookinged: int = 0
    createTime: str | None = None
    updateTime: str | None = None

    @classmethod
    def from_row(cls, row) -> "Book":
        return cls(
            bookName=row.get("BookName") or "",
            bookId=row.get("BookId") or "",
            author=row.get("Auth") or "",
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publishTime=row.get("PublishTime"),
            numStorage=int(row.get("NumStorage") or 0),
            numCanBorrow=int(row.get("NumCanBorrow") or 0),
            numBookinged=int(row.get("NumBookinged") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
