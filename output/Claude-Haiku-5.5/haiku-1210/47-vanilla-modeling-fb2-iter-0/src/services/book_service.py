"""Book catalogue service: CRUD, multi-condition search and inventory maintenance."""
from models.book import Book
from services.auth_service import auth_service
from utils.database import DB_ERRORS, DB_FAIL_MESSAGE, BusinessRuleError, db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    return None if value is None else str(value).strip()


def _check(result):
    ok, message = result
    if not ok:
        raise BusinessRuleError(message)


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category) or None
        publisher = _clean(publisher) or None
        publish_time = _clean(publish_time) or None
        for result in (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ):
            if not result[0]:
                return False, result[1]
        if publish_time is not None:
            ok, message = validator.validate_date(publish_time)
            if not ok:
                return False, message
        stock = validator.to_non_negative_int(0 if num_storage in (None, "") else num_storage)
        if stock is None:
            return False, "Stock quantity must be a non-negative integer."
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID '{book_id}' already exists."
        rowcount = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
        )
        if rowcount != 1:
            return False, DB_FAIL_MESSAGE
        log_operation("ADD_BOOK", auth_service.operator_id(), f"book={book_id} title={book_name}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        book_id = _clean(book_id)
        if not book_id:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return self._search("SELECT * FROM book ORDER BY BookName", ())

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return int(rows[0]["c"]) if rows else 0

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update fields. None = leave unchanged; empty string clears optional fields."""
        book_id = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    raise BusinessRuleError("Book not found.")
                updates = {}
                if book_name is not None:
                    book_name = _clean(book_name)
                    _check(validator.validate_book_name(book_name))
                    updates["BookName"] = book_name
                if auth is not None:
                    auth = _clean(auth)
                    _check(validator.validate_author(auth))
                    updates["Auth"] = auth
                if category is not None:
                    category = _clean(category) or None
                    _check(validator.validate_category(category))
                    updates["Category"] = category
                if publisher is not None:
                    publisher = _clean(publisher) or None
                    _check(validator.validate_publisher(publisher))
                    updates["Publisher"] = publisher
                if publish_time is not None:
                    publish_time = _clean(publish_time) or None
                    if publish_time is not None:
                        _check(validator.validate_date(publish_time))
                    updates["PublishTime"] = publish_time
                if num_storage is not None:
                    new_storage = validator.to_non_negative_int(num_storage)
                    if new_storage is None:
                        raise BusinessRuleError("Stock quantity must be a non-negative integer.")
                    loaned = int(book["NumStorage"] or 0) - int(book["NumCanBorrow"] or 0)
                    if new_storage < loaned:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {loaned} copies currently on loan.")
                    if int(book["NumBookinged"] or 0) > new_storage:
                        raise BusinessRuleError("Stock cannot be lower than the number of reservations.")
                    updates["NumStorage"] = new_storage
                    updates["NumCanBorrow"] = new_storage - loaned
                if not updates:
                    raise BusinessRuleError("No changes were specified.")
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), book_id),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("update_book", str(exc))
            return False, DB_FAIL_MESSAGE
        log_operation("UPDATE_BOOK", auth_service.operator_id(), f"book={book_id}")
        return True, f"Book '{book_id}' updated successfully."

    def delete_book(self, book_id):
        book_id = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT 1 AS found FROM book WHERE BookId = ?", (book_id,)) is None:
                    raise BusinessRuleError("Book not found.")
                records = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?",
                                    (book_id,))["c"]
                if records:
                    raise BusinessRuleError(
                        "This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("delete_book", str(exc))
            return False, DB_FAIL_MESSAGE
        log_operation("DELETE_BOOK", auth_service.operator_id(), f"book={book_id}")
        return True, f"Book '{book_id}' deleted successfully."

    def _search(self, sql, params):
        return [Book.from_row(r) for r in db_manager.execute_query(sql, params)]

    def search_by_title(self, keyword):
        """Fuzzy match: every book whose title contains the keyword."""
        keyword = _clean(keyword)
        if not keyword:
            return []
        return self._search(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{_escape_like(keyword)}%",))

    def search_by_author(self, author):
        author = _clean(author)
        if not author:
            return []
        return self._search("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (author,))

    def search_by_category(self, category):
        category = _clean(category)
        if not category:
            return []
        return self._search("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (category,))

    def search_by_id(self, book_id):
        book_id = _clean(book_id)
        if not book_id:
            return []
        return self._search("SELECT * FROM book WHERE BookId = ?", (book_id,))

    def search_by_publisher(self, publisher):
        publisher = _clean(publisher)
        if not publisher:
            return []
        return self._search("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (publisher,))


book_service = BookService()
