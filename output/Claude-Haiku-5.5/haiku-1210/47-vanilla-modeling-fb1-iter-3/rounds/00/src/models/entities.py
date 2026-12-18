"""Plain data objects mapped from database rows."""
from dataclasses import dataclass


@dataclass
class User:
    student_id: str
    name: str
    password: str
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def is_admin_user(self) -> bool:
        return self.is_admin == 1

    @property
    def role_name(self) -> str:
        return "Administrator" if self.is_admin_user else "Regular user"

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=str(row["StudentId"]),
            name=row["Name"],
            password=row["Password"],
            is_admin=int(row.get("IsAdmin") or 0),
            tel=row.get("tel"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class Book:
    book_id: str
    book_name: str
    auth: str
    category: str | None = None
    publisher: str | None = None
    publish_time: str | None = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @property
    def on_loan(self) -> int:
        return self.num_storage - self.num_can_borrow

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=str(row["BookId"]),
            book_name=row["BookName"],
            auth=row["Auth"],
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )


@dataclass
class UserBook:
    student_id: str
    book_id: str
    borrow_time: str | None
    return_time: str | None = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            student_id=str(row["StudentId"]),
            book_id=str(row["BookId"]),
            borrow_time=row.get("BorrowTime"),
            return_time=row.get("ReturnTime"),
            borrow_state=bool(row.get("BorrowState")),
            booking_state=int(row.get("BookingState") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
