"""Book entity."""


class Book:
    """A book title with its inventory figures."""

    def __init__(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0, num_can_borrow=0, num_bookinged=0,
                 create_time=None, update_time=None):
        self.book_name = book_name
        self.book_id = book_id
        self.auth = auth
        self.category = category
        self.publisher = publisher
        self.publish_time = publish_time
        self.num_storage = int(num_storage or 0)
        self.num_can_borrow = int(num_can_borrow or 0)
        self.num_bookinged = int(num_bookinged or 0)
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        """Build a Book from a database row (sqlite3.Row or dict)."""
        return cls(
            row["BookName"],
            row["BookId"],
            row["Auth"],
            row["Category"],
            row["Publisher"],
            row["PublishTime"],
            row["NumStorage"],
            row["NumCanBorrow"],
            row["NumBookinged"],
            row["CreateTime"],
            row["UpdateTime"],
        )

    @property
    def on_loan(self) -> int:
        """Number of copies currently borrowed."""
        return max(self.num_storage - self.num_can_borrow, 0)

    def to_dict(self) -> dict:
        return {
            "BookName": self.book_name,
            "BookId": self.book_id,
            "Auth": self.auth,
            "Category": self.category or "",
            "Publisher": self.publisher or "",
            "PublishTime": self.publish_time or "",
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_bookinged,
            "CreateTime": self.create_time or "",
            "UpdateTime": self.update_time or "",
        }

    def __repr__(self) -> str:
        return f"Book(book_id={self.book_id!r}, book_name={self.book_name!r})"
