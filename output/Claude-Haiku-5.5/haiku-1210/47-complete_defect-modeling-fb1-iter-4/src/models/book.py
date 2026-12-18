"""Book domain model."""


class Book:
    def __init__(self, book_id, book_name, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0, num_can_borrow=0, num_bookinged=0,
                 create_time=None, update_time=None):
        self.book_id = book_id
        self.book_name = book_name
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
        return cls(
            book_id=row.get("BookId"),
            book_name=row.get("BookName"),
            auth=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=row.get("NumStorage"),
            num_can_borrow=row.get("NumCanBorrow"),
            num_bookinged=row.get("NumBookinged"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    # Domain-model (camelCase) aliases
    @property
    def bookId(self):
        return self.book_id

    @property
    def bookName(self):
        return self.book_name

    @property
    def title(self):
        return self.book_name

    @property
    def author(self):
        return self.auth

    @property
    def publishTime(self):
        return self.publish_time

    @property
    def numStorage(self):
        return self.num_storage

    @property
    def numCanBorrow(self):
        return self.num_can_borrow

    @property
    def numBookinged(self):
        return self.num_bookinged

    @property
    def createTime(self):
        return self.create_time

    @property
    def updateTime(self):
        return self.update_time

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
            "NumBookinged": self.num_bookinged,
        }
