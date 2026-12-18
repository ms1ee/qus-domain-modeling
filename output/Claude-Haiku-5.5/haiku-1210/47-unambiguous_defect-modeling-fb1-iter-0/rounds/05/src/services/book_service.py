"""Book catalogue management: CRUD, multi-condition search and inventory fields."""
from models.entities import Book
from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    return "" if value is None else str(value).strip()


def _actor():
    user = auth_service.current_user
    return user.student_id if user else "system"


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a new book. Duplicate book IDs are rejected. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        pub_time = _clean(publish_time) or None
        stock_text = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_non_negative_int(stock_text),
        ]
        if pub_time is not None:
            checks.append(validator.validate_date(pub_time))
        for ok, message in checks:
            if not ok:
                return False, message
        stock = int(stock_text)
        try:
            with db_manager.transaction() as tx:
                if tx.one("SELECT BookId FROM book WHERE BookId = ?", (bid,)) is not None:
                    raise BusinessError(
                        f"Book ID '{bid}' already exists. Use the update function to modify it.")
                tx.update(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pub_time, stock, stock),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("add_book", _actor(), f"book={bid} stock={stock}")
        return True, f"Book '{name}' (ID {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            log_error("get_book_by_id", str(exc))
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return self._search("SELECT * FROM book ORDER BY BookName, BookId", ())

    def _search(self, sql, params):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError as exc:
            log_error("search_books", str(exc))
            return None
        return [Book.from_row(row) for row in rows]

    def search_by_title(self, keyword):
        """Fuzzy search: all books whose title contains the keyword."""
        kw = _clean(keyword)
        return self._search(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{_escape_like(kw)}%",))

    def search_by_author(self, author):
        """Exact search by author name."""
        return self._search("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (_clean(author),))

    def search_by_category(self, category):
        """Filter by category."""
        return self._search("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (_clean(category),))

    def search_by_book_id(self, book_id):
        """Exact search by book ID (at most one result)."""
        return self._search("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))

    def search_by_publisher(self, publisher):
        """Search by publisher name."""
        return self._search("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (_clean(publisher),))

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None = unchanged; empty string clears optional fields."""
        bid = _clean(book_id)
        updates = {}
        if book_name is not None:
            value = _clean(book_name)
            ok, message = validator.validate_book_name(value)
            if not ok:
                return False, message
            updates["BookName"] = value
        if auth is not None:
            value = _clean(auth)
            ok, message = validator.validate_author(value)
            if not ok:
                return False, message
            updates["Auth"] = value
        if category is not None:
            value = _clean(category) or None
            ok, message = validator.validate_category(value)
            if not ok:
                return False, message
            updates["Category"] = value
        if publisher is not None:
            value = _clean(publisher) or None
            ok, message = validator.validate_publisher(value)
            if not ok:
                return False, message
            updates["Publisher"] = value
        if publish_time is not None:
            value = _clean(publish_time) or None
            if value is not None:
                ok, message = validator.validate_date(value)
                if not ok:
                    return False, message
            updates["PublishTime"] = value
        new_stock = None
        if num_storage is not None:
            text = _clean(num_storage)
            ok, message = validator.validate_non_negative_int(text)
            if not ok:
                return False, message
            new_stock = int(text)
        if not updates and new_stock is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as tx:
                book = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found.")
                if new_stock is not None:
                    on_loan = book["NumStorage"] - book["NumCanBorrow"]
                    if new_stock < on_loan:
                        raise BusinessError(
                            f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan.")
                    if new_stock < book["NumBookinged"]:
                        raise BusinessError(
                            f"Stock cannot be lower than the {book['NumBookinged']} pending reservation(s).")
                    delta = new_stock - book["NumStorage"]
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = book["NumCanBorrow"] + delta
                if not updates:
                    raise BusinessError("No changes were provided.")
                assignments = ", ".join(f"{column} = ?" for column in updates)
                tx.update(
                    f"UPDATE book SET {assignments}, UpdateTime = datetime('now','localtime') "
                    "WHERE BookId = ?",
                    list(updates.values()) + [bid],
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("update_book", _actor(), f"book={bid} fields={','.join(updates)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only allowed when no copies are on loan and no reservations exist."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as tx:
                book = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found.")
                active = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (bid,))["c"]
                if active or book["NumCanBorrow"] != book["NumStorage"]:
                    raise BusinessError(
                        f"Cannot delete: {active} active loan(s) or reservation(s) exist for this book.")
                tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("delete_book", _actor(), f"book={bid}")
        return True, "Book deleted."


book_service = BookService()
