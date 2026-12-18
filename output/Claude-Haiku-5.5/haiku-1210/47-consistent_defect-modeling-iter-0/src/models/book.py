"""Book entity."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class Book:
    bookId: str
    title: str
    author: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publishTime: Optional[str] = None
    numStorage: int = 0        # total copies
    numCanBorrow: int = 0      # copies currently available
    numBookinged: int = 0      # reservations in the queue
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @property
    def on_loan(self) -> int:
        return max(self.numStorage - self.numCanBorrow, 0)

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Book":
        return cls(
            bookId=row["BookId"],
            title=row["BookName"],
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

    def to_record(self) -> dict[str, Any]:
        """Export representation with the database column names."""
        return {
            "BookName": self.title,
            "BookId": self.bookId,
            "Auth": self.author,
            "Category": self.category,
            "Publisher": self.publisher,
            "PublishTime": self.publishTime,
            "NumStorage": self.numStorage,
            "NumCanBorrow": self.numCanBorrow,
            "NumBookinged": self.numBookinged,
        }
