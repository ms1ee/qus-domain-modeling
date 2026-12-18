"""Book domain model."""
from dataclasses import dataclass
from typing import Optional

_ALIASES = {
    "BookName": "bookName",
    "book_name": "bookName",
    "title": "bookName",
    "BookId": "bookId",
    "book_id": "bookId",
    "Auth": "author",
    "auth": "author",
    "Category": "category",
    "Publisher": "publisher",
    "PublishTime": "publishTime",
    "publish_time": "publishTime",
    "NumStorage": "numStorage",
    "num_storage": "numStorage",
    "NumCanBorrow": "numCanBorrow",
    "num_can_borrow": "numCanBorrow",
    "NumBookinged": "numBookinged",
    "num_bookinged": "numBookinged",
    "CreateTime": "createTime",
    "UpdateTime": "updateTime",
}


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

    def __getattr__(self, name):
        # Only called when normal attribute lookup fails: provide DB-style aliases.
        target = _ALIASES.get(name)
        if target is not None:
            return getattr(self, target)
        raise AttributeError(f"'Book' object has no attribute '{name}'")

    def __getitem__(self, key):
        try:
            return getattr(self, key)
        except AttributeError:
            raise KeyError(key)

    def get(self, key, default=None):
        try:
            return getattr(self, key)
        except AttributeError:
            return default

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
