"""Book catalogue management service (CRUD, search, inventory fields)."""

from models.entities import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _like_escape(keyword: str) -> str:
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _optional(value):
    text = str(value).strip()
    return text if text else None


class BookService:
    """Create, read, update, delete and search books."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        raw_stock = 0 if num_storage in (None, "") else num_storage
        checks = (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(raw_stock),
        )
        for valid, error in checks:
            if not valid:
                return False, error
        bid = str(book_id).strip()
        title = book_name.strip()
        stock = int(str(raw_stock).strip())
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (title, bid, auth.strip(),
                 _optional(category) if category is not None else None,
                 _optional(publisher) if publisher is not None else None,
                 _optional(publish_time) if publish_time is not None else None,
                 stock, stock),
            )
        except DatabaseError:
            return False, "Adding the book failed because of a database error."
        log_operation("add_book", auth_service.actor_id(), f"added book {bid} '{title}' (stock {stock})")
        return True, f"Book '{title}' (ID: {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        books = self._query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return books[0] if books else None

    def get_all_books(self) -> list:
        return self._query("SELECT * FROM book ORDER BY BookId")

    def search_by_title(self, keyword) -> list:
        kw = str(keyword or "").strip()
        if not kw:
            return []
        pattern = "%" + _like_escape(kw) + "%"
        return self._query(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName", (pattern,))

    def search_by_author(self, author) -> list:
        return self._query("SELECT * FROM book WHERE Auth = ? ORDER BY BookName",
                           (str(author or "").strip(),))

    def search_by_category(self, category) -> list:
        return self._query("SELECT * FROM book WHERE Category = ? ORDER BY BookName",
                           (str(category or "").strip(),))

    def search_by_id(self, book_id):
        return self.get_book_by_id(book_id)

    def search_by_publisher(self, publisher) -> list:
        return self._query("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName",
                           (str(publisher or "").strip(),))

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        bid = str(book_id or "").strip()
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_optional_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
        for valid, error in checks:
            if not valid:
                return False, error

        assignments, params = [], []
        if book_name is not None:
            assignments.append("BookName = ?")
            params.append(book_name.strip())
        if auth is not None:
            assignments.append("Auth = ?")
            params.append(auth.strip())
        if category is not None:
            assignments.append("Category = ?")
            params.append(_optional(category))
        if publisher is not None:
            assignments.append("Publisher = ?")
            params.append(_optional(publisher))
        if publish_time is not None:
            assignments.append("PublishTime = ?")
            params.append(_optional(publish_time))
        new_stock = int(str(num_storage).strip()) if num_storage is not None else None
        if not assignments and new_stock is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as tx:
                if new_stock is not None:
                    rows = tx.query("SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                    if not rows:
                        return False, "Book not found."
                    diff = new_stock - rows[0]["NumStorage"]
                    new_available = rows[0]["NumCanBorrow"] + diff
                    if new_available < 0:
                        return False, "New stock is lower than the number of copies currently on loan."
                    assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([new_stock, new_available])
                tx.update(
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    tuple(params + [bid]),
                )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_book", auth_service.actor_id(), f"updated book {bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        bid = str(book_id or "").strip()
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as tx:
                count = tx.query("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))[0]["c"]
                if count:
                    return False, "Cannot delete: this book has circulation records."
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", auth_service.actor_id(), f"deleted book {bid}")
        return True, f"Book '{bid}' deleted successfully."

    def _query(self, sql, params=()) -> list:
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]


book_service = BookService()
