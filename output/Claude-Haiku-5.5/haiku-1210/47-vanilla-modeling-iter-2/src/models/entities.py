"""Entity classes built from database rows."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class User:
    student_id: str
    name: str
    password: str  # MD5 hash, never plaintext
    is_admin: int = 0
    tel: Optional[str] = None
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @property
    def admin(self):
        return int(self.is_admin or 0) == 1

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=row["IsAdmin"] or 0,
            tel=row["tel"],
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )


@dataclass
class Book:
    book_id: str
    book_name: str
    auth: str
    category: Optional[str]
    publisher: Optional[str]
    publish_time: Optional[str]
    num_storage: int
    num_can_borrow: int
    num_booking: int
    create_time: Optional[str] = None
    update_time: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row["BookId"],
            book_name=row["BookName"],
            auth=row["Auth"],
            category=row["Category"],
            publisher=row["Publisher"],
            publish_time=row["PublishTime"],
            num_storage=row["NumStorage"] or 0,
            num_can_borrow=row["NumCanBorrow"] or 0,
            num_booking=row["NumBookinged"] or 0,
            create_time=row["CreateTime"],
            update_time=row["UpdateTime"],
        )
