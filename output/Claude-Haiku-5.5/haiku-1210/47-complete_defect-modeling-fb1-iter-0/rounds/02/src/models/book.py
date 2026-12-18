"""Book entity mapped to the `book` table."""


class Book:
    """Represents one row of the book table."""

    def __init__(self, bookName, bookId, author, category=None, publisher=None, publishTime=None,
                 numStorage=0, numCanBorrow=0, numBookinged=0, createTime=None, updateTime=None):
        self.bookName = bookName
        self.bookId = bookId
        self.author = author
        self.category = category
        self.publisher = publisher
        self.publishTime = publishTime
        self.numStorage = int(numStorage or 0)
        self.numCanBorrow = int(numCanBorrow or 0)
        self.numBookinged = int(numBookinged or 0)
        self.createTime = createTime
        self.updateTime = updateTime

    @classmethod
    def from_row(cls, row):
        return cls(
            bookName=row.get("BookName"),
            bookId=row.get("BookId"),
            author=row.get("Auth"),
            category=row.get("Category"),
            publisher=row.get("Publisher"),
            publishTime=row.get("PublishTime"),
            numStorage=row.get("NumStorage"),
            numCanBorrow=row.get("NumCanBorrow"),
            numBookinged=row.get("NumBookinged"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )

    def to_dict(self):
        return {
            "BookId": self.bookId,
            "BookName": self.bookName,
            "Auth": self.author,
            "Category": self.category,
            "Publisher": self.publisher,
            "PublishTime": self.publishTime,
            "NumStorage": self.numStorage,
            "NumCanBorrow": self.numCanBorrow,
            "NumBookinged": self.numBookinged,
        }

    def __repr__(self):
        return f"Book(bookId={self.bookId!r}, bookName={self.bookName!r})"
