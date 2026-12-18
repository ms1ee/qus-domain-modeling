"""Book domain model."""
from config.settings import LOW_STOCK_THRESHOLD


class Book:
    """Represents one row of the book table."""

    def __init__(self, book_id, book_name, author, category=None, publisher=None,
                 publish_time=None, num_storage=0, num_can_borrow=0, num_booked=0,
                 create_time=None, update_time=None):
        self.book_id = book_id
        self.book_name = book_name
        self.author = author
        self.category = category
        self.publisher = publisher
        self.publish_time = publish_time
        self.num_storage = int(num_storage or 0)
        self.num_can_borrow = int(num_can_borrow or 0)
        self.num_booked = int(num_booked or 0)
        self.create_time = create_time
        self.update_time = update_time

    @property
    def is_low_stock(self):
        return self.num_can_borrow < LOW_STOCK_THRESHOLD

    @classmethod
    def from_row(cls, row):
        return cls(
            book_id=row.get("BookId"),
            book_name=row.get("BookName"),
            author=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=row.get("NumStorage"),
            num_can_borrow=row.get("NumCanBorrow"),
            num_booked=row.get("NumBookinged"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_export_dict(self):
        return {
            "book_id": self.book_id,
            "book_name": self.book_name,
            "author": self.author,
            "category": self.category,
            "publisher": self.publisher,
            "publish_time": self.publish_time,
            "num_storage": self.num_storage,
            "num_can_borrow": self.num_can_borrow,
            "num_booked": self.num_booked,
        }
