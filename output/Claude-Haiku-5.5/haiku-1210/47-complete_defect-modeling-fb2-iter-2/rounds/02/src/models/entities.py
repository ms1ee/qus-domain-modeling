"""Domain entities built from database rows."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    """A library user account (regular user or administrator)."""

    student_id: str
    name: str
    password: str
    is_admin: int
    tel: Optional[str]
    create_time: Optional[str]
    update_time: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row.get("StudentId"),
            name=row.get("Name"),
            password=row.get("Password"),
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def role_name(self):
        return "Administrator" if self.is_admin == 1 else "Regular User"


@dataclass
class Book:
    """A book title with its inventory counters."""

    book_id: str
    title: str
    author: str
    category: Optional[str]
    publisher: Optional[str]
    publish_time: Optional[str]
    num_storage: int
    num_can_borrow: int
    num_booked: int
    create_time: Optional[str]
    update_time: Optional[str]

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row.get("BookId"),
            title=row.get("BookName"),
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
