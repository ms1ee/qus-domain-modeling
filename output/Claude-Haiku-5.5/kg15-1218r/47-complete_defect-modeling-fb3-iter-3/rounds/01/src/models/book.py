"""Book domain model (row of the ``book`` table)."""


class Book:
    """Represents a book title and its inventory state."""

    def __init__(self, book_name, book_id, author, category=None, publisher=None,
                 publish_time=None, num_storage=0, num_can_borrow=0, num_booking=0,
                 create_time=None, update_time=None):
        self.book_name = book_name
        self.book_id = book_id
        self.author = author
        self.category = category
        self.publisher = publisher
        self.publish_time = publish_time
        self.num_storage = int(num_storage or 0)
        self.num_can_borrow = int(num_can_borrow or 0)
        self.num_booking = int(num_booking or 0)
        self.create_time = create_time
        self.update_time = update_time

    @classmethod
    def from_row(cls, row):
        if not row:
            return None
        return cls(
            book_name=row.get("BookName"),
            book_id=row.get("BookId"),
            author=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=row.get("NumStorage"),
            num_can_borrow=row.get("NumCanBorrow"),
            num_booking=row.get("NumBookinged"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self):
        return {
            "BookName": self.book_name,
            "BookId": self.book_id,
            "Auth": self.author,
            "Category": self.category or "",
            "Publisher": self.publisher or "",
            "PublishTime": self.publish_time or "",
            "NumStorage": self.num_storage,
            "NumCanBorrow": self.num_can_borrow,
            "NumBookinged": self.num_booking,
        }
