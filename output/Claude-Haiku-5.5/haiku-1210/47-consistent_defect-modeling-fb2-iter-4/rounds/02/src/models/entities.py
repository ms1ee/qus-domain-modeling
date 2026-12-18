"""Domain entities mapped from database rows."""
from dataclasses import dataclass


def _lower_keys(row):
    return {str(key).lower(): value for key, value in dict(row).items()}


@dataclass
class User:
    """A library user account (regular user or administrator)."""

    student_id: str
    name: str
    password_hash: str
    is_admin: int = 0
    tel: str | None = None
    create_time: str | None = None
    update_time: str | None = None

    @property
    def is_administrator(self) -> bool:
        return bool(self.is_admin)

    @classmethod
    def from_row(cls, row):
        r = _lower_keys(row)
        return cls(
            student_id=r.get("studentid"),
            name=r.get("name"),
            password_hash=r.get("password"),
            is_admin=int(r.get("isadmin") or 0),
            tel=r.get("tel"),
            create_time=r.get("createtime"),
            update_time=r.get("updatetime"),
        )


@dataclass
class Book:
    """A catalogue entry with stock counters."""

    book_id: str
    book_name: str
    author: str
    category: str | None = None
    publisher: str | None = None
    publish_time: str | None = None
    num_storage: int = 0
    num_can_borrow: int = 0
    num_booked: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        r = _lower_keys(row)
        return cls(
            book_id=r.get("bookid"),
            book_name=r.get("bookname"),
            author=r.get("auth"),
            category=r.get("category"),
            publisher=r.get("publisher"),
            publish_time=r.get("publishtime"),
            num_storage=int(r.get("numstorage") or 0),
            num_can_borrow=int(r.get("numcanborrow") or 0),
            num_booked=int(r.get("numbookinged") or 0),
            create_time=r.get("createtime"),
            update_time=r.get("updatetime"),
        )


@dataclass
class CirculationRecord:
    """A loan or reservation record linking a user and a book."""

    record_id: int
    student_id: str
    book_id: str
    borrow_time: str
    return_time: str | None = None
    borrow_state: bool = False
    booking_state: int = 0
    create_time: str | None = None
    update_time: str | None = None

    @classmethod
    def from_row(cls, row):
        r = _lower_keys(row)
        return cls(
            record_id=int(r.get("recordid") or 0),
            student_id=r.get("studentid"),
            book_id=r.get("bookid"),
            borrow_time=r.get("borrowtime"),
            return_time=r.get("returntime"),
            borrow_state=bool(r.get("borrowstate")),
            booking_state=int(r.get("bookingstate") or 0),
            create_time=r.get("createtime"),
            update_time=r.get("updatetime"),
        )
