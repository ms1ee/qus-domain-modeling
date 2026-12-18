"""Data entities mirroring the database tables (camelCase attributes)."""
from dataclasses import dataclass, fields
from typing import Optional


def _build(cls, row):
    return cls(**{f.name: row.get(f.name) for f in fields(cls)})


@dataclass
class User:
    studentId: str
    name: str
    password: str
    isAdmin: int = 0
    tel: Optional[str] = None
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return _build(cls, row)

    @property
    def is_admin(self) -> bool:
        return bool(self.isAdmin)


@dataclass
class Book:
    bookId: str
    bookName: str
    author: str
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
        return _build(cls, row)


@dataclass
class CirculationRecord:
    studentId: str
    bookId: str
    borrowTime: Optional[str] = None
    returnTime: Optional[str] = None
    borrowState: int = 0
    bookingState: int = 0
    createTime: Optional[str] = None
    updateTime: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return _build(cls, row)

    @property
    def is_borrowed(self) -> bool:
        return bool(self.borrowState)
