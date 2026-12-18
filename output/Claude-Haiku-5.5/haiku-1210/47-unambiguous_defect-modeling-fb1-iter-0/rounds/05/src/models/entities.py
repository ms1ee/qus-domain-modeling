"""Data models mapped from database rows.

Attributes are available in snake_case (e.g. student_id), camelCase from the
domain model (e.g. studentId), and PRD column names (e.g. StudentId). Records
also support dict-style access such as record["StudentId"].
"""
from dataclasses import dataclass
from typing import Optional


class _Record:
    """Mixin providing alias lookup for attribute and key access."""

    _ALIASES = {}

    def __getattr__(self, name):
        # Only called when normal attribute lookup fails.
        aliases = type(self)._ALIASES
        if name in aliases:
            return getattr(self, aliases[name])
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def __getitem__(self, key):
        aliases = type(self)._ALIASES
        attr = aliases.get(key, key)
        try:
            return getattr(self, attr)
        except AttributeError as exc:
            raise KeyError(key) from exc

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def to_dict(self):
        return {name: getattr(self, name) for name in self.__dataclass_fields__}


@dataclass
class User(_Record):
    student_id: str
    name: str
    password: str
    is_admin: int
    tel: Optional[str]
    create_time: Optional[str]
    update_time: Optional[str]

    _ALIASES = {
        "StudentId": "student_id", "studentId": "student_id",
        "Name": "name",
        "Password": "password",
        "IsAdmin": "is_admin", "isAdmin": "is_admin",
        "tel": "tel",
        "CreateTime": "create_time", "createTime": "create_time",
        "UpdateTime": "update_time", "updateTime": "update_time",
        "role": "role_name",
    }

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row["IsAdmin"] or 0),
            tel=row["tel"],
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )

    @property
    def role_name(self):
        return "Administrator" if self.is_admin else "Regular User"


@dataclass
class Book(_Record):
    book_name: str
    book_id: str
    auth: str
    category: Optional[str]
    publisher: Optional[str]
    publish_time: Optional[str]
    num_storage: int
    num_can_borrow: int
    num_booked: int
    create_time: Optional[str]
    update_time: Optional[str]

    _ALIASES = {
        "BookName": "book_name", "bookName": "book_name", "title": "book_name",
        "BookId": "book_id", "bookId": "book_id",
        "Auth": "auth", "author": "auth", "Author": "auth",
        "Category": "category",
        "Publisher": "publisher",
        "PublishTime": "publish_time", "publishTime": "publish_time",
        "NumStorage": "num_storage", "numStorage": "num_storage",
        "NumCanBorrow": "num_can_borrow", "numCanBorrow": "num_can_borrow",
        "NumBookinged": "num_booked", "numBookinged": "num_booked",
        "CreateTime": "create_time", "createTime": "create_time",
        "UpdateTime": "update_time", "updateTime": "update_time",
    }

    @classmethod
    def from_row(cls, row):
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            auth=row["Auth"],
            category=row["Category"],
            publisher=row["Publisher"],
            publish_time=row["PublishTime"],
            num_storage=int(row["NumStorage"] or 0),
            num_can_borrow=int(row["NumCanBorrow"] or 0),
            num_booked=int(row["NumBookinged"] or 0),
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )


@dataclass
class Circulation(_Record):
    student_id: str
    book_id: str
    borrow_time: Optional[str]
    return_time: Optional[str]
    borrow_state: bool
    booking_state: int
    create_time: Optional[str]
    update_time: Optional[str]

    _ALIASES = {
        "StudentId": "student_id", "studentId": "student_id",
        "BookId": "book_id", "bookId": "book_id",
        "BorrowTime": "borrow_time", "borrowTime": "borrow_time",
        "ReturnTime": "return_time", "returnTime": "return_time",
        "BorrowState": "borrow_state", "borrowState": "borrow_state",
        "BookingState": "booking_state", "bookingState": "booking_state",
        "CreateTime": "create_time", "createTime": "create_time",
        "UpdateTime": "update_time", "updateTime": "update_time",
    }

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            book_id=row["BookId"],
            borrow_time=row["BorrowTime"],
            return_time=row["ReturnTime"],
            borrow_state=bool(row["BorrowState"]),
            booking_state=int(row["BookingState"] or 0),
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )
