"""Domain entities mapped from database rows."""

from dataclasses import dataclass


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: int
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def is_admin_user(self) -> bool:
        return self.is_admin == 1

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            student_id=row["StudentId"],
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Book:
    book_name: str
    book_id: str
    author: str
    category: str | None
    publisher: str | None
    publish_time: str | None
    num_storage: int
    num_can_borrow: int
    num_booking: int
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "Book":
        return cls(
            book_name=row["BookName"],
            book_id=row["BookId"],
            author=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booking=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_row(self) -> dict:
        return {
            "BookId": self.book_id,
            "BookName": self.book_name,
            "Auth": self.author,
            "Category": self.category or "",
            "Publisher": self.publisher or "",
            "PublishTime": self.publish_time or "",
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_booking,
        }
