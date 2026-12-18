"""Book entity."""


class Book:
    def __init__(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0, num_can_borrow=0, num_booked=0,
                 create_time=None, update_time=None):
        self.book_name = book_name
        self.book_id = book_id
        self.auth = auth
        self.category = category
        self.publisher = publisher
        self.publish_time = publish_time
        self.num_storage = int(num_storage or 0)
        self.num_can_borrow = int(num_can_borrow or 0)
        self.num_booked = int(num_booked or 0)
        self.create_time = create_time
        self.update_time = update_time

    @property
    def on_loan(self):
        return self.num_storage - self.num_can_borrow

    @classmethod
    def from_row(cls, row):
        return cls(row.get("BookName"), row.get("BookId"), row.get("Auth"),
                   row.get("Category"), row.get("Publisher"), row.get("PublishTime"),
                   row.get("NumStorage"), row.get("NumCanBorrow"), row.get("NumBookinged"),
                   row.get("CreateTime"), row.get("UpdateTime"))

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
        }
