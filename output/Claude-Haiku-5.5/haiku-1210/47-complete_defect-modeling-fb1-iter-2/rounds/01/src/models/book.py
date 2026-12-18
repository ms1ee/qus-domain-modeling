"""Book domain model."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class Book:
    bookName: str
    bookId: str
    author: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publishTime: Optional[str] = None
    numStorage: int = 0
    numCanBorrow: int = 0
    numBookinged: int = 0
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def on_loan(self):
        return self.numStorage - self.numCanBorrow

    @classmethod
    def from_row(cls, row):
        return cls(
            bookName=row["BookName"],
            bookId=row["BookId"],
            author=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publishTime=row.get("PublishTime"),
            numStorage=int(row.get("NumStorage") or 0),
            numCanBorrow=int(row.get("NumCanBorrow") or 0),
            numBookinged=int(row.get("NumBookinged") or 0),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )
