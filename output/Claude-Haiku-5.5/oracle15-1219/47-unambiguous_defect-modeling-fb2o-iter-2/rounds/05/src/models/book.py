"""Book domain model."""


class Book:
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

    @property
    def on_loan(self):
        return self.num_storage - self.num_can_borrow

    def is_low_stock(self, threshold):
        return self.num_can_borrow < threshold

    def to_dict(self):
        return {
            "book_id": self.book_id,
            "book_name": self.book_name,
            "auth": self.auth,
            "category": self.category,
            "publisher": self.publisher,
            "publish_time": self.publish_time,
            "num_storage": self.num_storage,
            "num_can_borrow": self.num_can_borrow,
            "num_booked": self.num_booked,
        }
