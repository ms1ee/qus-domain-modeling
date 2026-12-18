"""Book entity."""


class Book:
    def __init__(self, book_name, book_id, author, category=None, publisher=None, publish_time=None,
                 num_storage=0, num_can_borrow=0, num_bookinged=0, create_time=None, update_time=None):
        self.book_name = book_name
        self.book_id = book_id
        self.author = author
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
            book_name=row.get("BookName"),
            book_id=row.get("BookId"),
            author=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publish_time=row.get("PublishTime"),
            num_storage=row.get("NumStorage"),
            num_can_borrow=row.get("NumCanBorrow"),
            num_bookinged=row.get("NumBookinged"),
            create_time=row.get("CreateTime"),
            update_time=row.get("UpdateTime"),
        )

    def to_dict(self) -> dict:
        return {
            "book_name": self.book_name,
            "book_id": self.book_id,
            "author": self.author,
            "category": self.category,
            "publisher": self.publisher,
            "publish_time": self.publish_time,
            "num_storage": self.num_storage,
            "num_can_borrow": self.num_can_borrow,
            "num_bookinged": self.num_bookinged,
        }

    def __repr__(self):
        return f"Book(book_id={self.book_id!r}, book_name={self.book_name!r})"
