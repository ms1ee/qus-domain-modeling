"""Book domain model."""

from dataclasses import dataclass


@dataclass
class Book:
    book_name: str
    book_id: str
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
    def status(self):
        if self.num_can_borrow > 0:
            return "Available"
        if self.num_booked < self.num_storage:
            return "Out of stock (reservations accepted)"
        return "Out of stock (reservation queue full)"

    @classmethod
    def from_row(cls, row):
        return cls(
            book_name=row.get("BookName", ""),
            book_id=row.get("BookId", ""),
            auth=row.get("Auth", ""),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=int(row.get("NumStorage") or 0),
            num_can_borrow=int(row.get("NumCanBorrow") or 0),
            num_booked=int(row.get("NumBookinged") or 0),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )
