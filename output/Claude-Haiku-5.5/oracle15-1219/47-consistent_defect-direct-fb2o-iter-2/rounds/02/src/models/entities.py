"""Plain data objects returned by the service layer."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: bool = False
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def role_name(self):
        return "Administrator" if self.is_admin else "Regular User"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=bool(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Book:
    book_name: str
    book_id: str
    auth: str
    category: Optional[str] = None
    publisher: Optional[str] = None
    publish_time: Optional[str] = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            auth=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=row.get("NumStorage") or 0,
            num_can_borrow=row.get("NumCanBorrow") or 0,
            num_booked=row.get("NumBookinged") or 0,
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self):
        return {
            "book_id": self.book_id,
            "book_name": self.book_name,
            "auth": self.auth,
            "category": self.category or "-",
            "publisher": self.publisher or "-",
            "publish_time": self.publish_time or "-",
            "num_storage": self.num_storage,
            "num_can_borrow": self.num_can_borrow,
            "num_booked": self.num_booked,
        }
