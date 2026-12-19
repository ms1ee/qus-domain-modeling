"""Book model: represents a row of the book table."""


class Book:
    """A book title with its inventory figures."""

    def __init__(self, book_id, book_name, auth, category=None, publisher=None, publish_time=None,
                 num_storage=0, num_can_borrow=0, num_booked=0, create_time=None, update_time=None):
        self.book_id = str(book_id) if book_id is not None else ""
        self.book_name = book_name
        self.auth = auth
        self.category = category
        self.publisher = publisher
        self.publish_time = publish_time
        self.num_storage = int(num_storage or 0)
        self.num_can_borrow = int(num_can_borrow or 0)
        self.num_booked = int(num_booked or 0)
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        return cls(
            row.get("BookId"),
            row.get("BookName"),
            row.get("Auth"),
            row.get("Category"),
            row.get("Publisher"),
            row.get("PublishTime"),
            row.get("NumStorage"),
            row.get("NumCanBorrow"),
            row.get("NumBookinged"),
            row.get("CreateTime"),
            row.get("UpdateTime"),
        )

    @property
    def author(self):
        return self.auth

    def __repr__(self):
        return f"Book(book_id={self.book_id!r}, title={self.book_name!r}, stock={self.num_storage})"
