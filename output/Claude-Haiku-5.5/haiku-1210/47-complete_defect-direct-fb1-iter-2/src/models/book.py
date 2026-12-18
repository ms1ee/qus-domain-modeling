"""Book model. Supports attribute access and database-column key access."""


class Book:
    """A book title in the catalogue."""

    def __init__(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None,
                 num_storage=0, num_can_borrow=0, num_booking=0):
        self.book_name = book_name
        self.book_id = book_id
        self.auth = auth
        self.category = category
        self.publisher = publisher
        self.publish_time = publish_time
        self.num_storage = num_storage
        self.num_can_borrow = num_can_borrow
        self.num_booking = num_booking

    @classmethod
    def from_row(cls, row):
        return cls(
            book_name=row.get("BookName"),
            book_id=row.get("BookId"),
            auth=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=row.get("NumStorage") or 0,
            num_can_borrow=row.get("NumCanBorrow") or 0,
            num_booking=row.get("NumBookinged") or 0,
        )

    def to_dict(self):
        return {
            "BookName": self.book_name,
            "BookId": self.book_id,
            "Auth": self.auth,
            "Category": self.category,
            "Publisher": self.publisher,
            "PublishTime": self.publish_time,
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_booking,
        }

    def __getitem__(self, key):
        return self.to_dict()[key]

    def get(self, key, default=None):
        return self.to_dict().get(key, default)

    def __repr__(self):
        return f"Book(book_id={self.book_id!r}, book_name={self.book_name!r})"
