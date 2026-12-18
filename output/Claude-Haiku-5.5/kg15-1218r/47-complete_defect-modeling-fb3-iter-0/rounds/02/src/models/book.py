"""Book domain model (row of the book table)."""


class Book:
    """A book title with its inventory figures.

    num_storage: total copies owned by the library.
    num_can_borrow: copies currently on the shelf and available for loan.
    num_booked: number of users waiting in the reservation queue.
    """

    def __init__(self, book_id, book_name, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0, num_can_borrow=0, num_booked=0,
                 create_time=None, update_time=None):
        self.book_id = book_id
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
        if not row:
            return None
        return cls(
            book_id=row.get("BookId"),
            book_name=row.get("BookName"),
            auth=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=row.get("NumStorage") or 0,
            num_can_borrow=row.get("NumCanBorrow") or 0,
            num_booked=row.get("NumBookinged") or 0,
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    @property
    def loaned_copies(self):
        return max(self.num_storage - self.num_can_borrow, 0)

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
            "NumBookinged": self.num_booked,
            "CreateTime": self.create_time,
            "UpdateTime": self.update_time,
        }

    def __repr__(self):
        return f"Book(book_id={self.book_id!r}, book_name={self.book_name!r})"
