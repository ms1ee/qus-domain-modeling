"""Book catalogue service: CRUD, multi-condition search and inventory fields."""
import sqlite3

from models.book import Book
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

# Note on inventory fields:
#   NumStorage    - copies currently on the shelf (decreases on borrow, increases on return)
#   NumCanBorrow  - copies available for loan (kept equal to NumStorage)
#   NumBookinged  - number of pending reservations in the queue


def _clean(value):
    return "" if value is None else str(value).strip()


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _count_loans(conn, book_id):
    return conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
        (book_id,)).fetchone()["c"]


class BookService:
    """Business logic for books. Permission checks are done by the menus."""

    def _validate_fields(self, book_name=None, auth=None, category=None, publisher=None,
                         publish_time=None, num_storage=None):
        if book_name is not None:
            ok, msg = validator.validate_text(book_name, "Book title", 30, required=True)
            if not ok:
                return False, msg
        if auth is not None:
            ok, msg = validator.validate_text(auth, "Author", 20, required=True)
            if not ok:
                return False, msg
        if category is not None:
            ok, msg = validator.validate_text(category, "Category", 10, required=False)
            if not ok:
                return False, msg
        if publisher is not None:
            ok, msg = validator.validate_text(publisher, "Publisher", 30, required=False)
            if not ok:
                return False, msg
        if publish_time is not None:
            ok, msg = validator.validate_optional_date(publish_time)
            if not ok:
                return False, msg
        if num_storage is not None:
            ok, msg = validator.validate_non_negative_int(num_storage, "Stock quantity")
            if not ok:
                return False, msg
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (bool success, str message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        pub_time = _clean(publish_time) or None
        stock_text = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)

        ok, msg = validator.validate_text(name, "Book title", 30, required=True)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_text(author, "Author", 20, required=True)
        if not ok:
            return False, msg
        ok, msg = validator.validate_text(cat or "", "Category", 10, required=False)
        if not ok:
            return False, msg
        ok, msg = validator.validate_text(pub or "", "Publisher", 30, required=False)
        if not ok:
            return False, msg
        ok, msg = validator.validate_optional_date(pub_time or "")
        if not ok:
            return False, msg
        ok, msg = validator.validate_non_negative_int(stock_text, "Stock quantity")
        if not ok:
            return False, msg
        if self.get_book_by_id(bid) is not None:
            return False, f"A book with ID '{bid}' already exists."

        stock = int(stock_text)
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, pub_time, stock, stock),
            )
        except sqlite3.IntegrityError:
            return False, f"A book with ID '{bid}' already exists."
        except Exception as exc:
            log_error("add_book", str(exc))
            return False, "Failed to add the book due to a database error."
        log_operation("ADD_BOOK", auth_service.operator_id(), f"book={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return rows[0]["c"] if rows else 0

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged; '' clears an optional field."""
        bid = _clean(book_id)
        values = (book_name, auth, category, publisher, publish_time, num_storage)
        if all(v is None for v in values):
            return False, "No changes were specified."
        ok, msg = self._validate_fields(book_name, auth, category, publisher,
                                        publish_time, num_storage)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                assignments, params = [], []
                if book_name is not None:
                    assignments.append("BookName = ?")
                    params.append(_clean(book_name))
                if auth is not None:
                    assignments.append("Auth = ?")
                    params.append(_clean(auth))
                if category is not None:
                    assignments.append("Category = ?")
                    params.append(_clean(category) or None)
                if publisher is not None:
                    assignments.append("Publisher = ?")
                    params.append(_clean(publisher) or None)
                if publish_time is not None:
                    assignments.append("PublishTime = ?")
                    params.append(_clean(publish_time) or None)
                if num_storage is not None:
                    new_stock = int(_clean(num_storage))
                    assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([new_stock, new_stock])
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        except Exception as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        log_operation("UPDATE_BOOK", auth_service.operator_id(), f"book={bid}")
        return True, f"Book '{bid}' updated successfully. Changes saved to the database."

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan."""
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                loans = _count_loans(conn, bid)
                if loans:
                    return False, (f"Cannot delete: {loans} copy(ies) are currently on loan. "
                                   "Wait for them to be returned first.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except Exception as exc:
            log_error("delete_book", str(exc))
            return False, "Failed to delete the book due to a database error."
        log_operation("DELETE_BOOK", auth_service.operator_id(), f"book={bid}")
        return True, f"Book '{bid}' and its circulation records have been deleted."

    def _query(self, conditions, params):
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = db_manager.execute_query(
            f"SELECT * FROM book{where} ORDER BY BookName, BookId", tuple(params))
        return [Book.from_row(row) for row in rows]

    def search_by_title(self, keyword):
        """Fuzzy title search (partial match)."""
        ok, _ = validator.validate_search_keyword(keyword)
        if not ok:
            return []
        pattern = f"%{_like_escape(_clean(keyword))}%"
        return self._query(["BookName LIKE ? ESCAPE '\\'"], [pattern])

    def search_by_author(self, author):
        """Exact author search."""
        return self._query(["Auth = ?"], [_clean(author)]) if _clean(author) else []

    def search_by_category(self, category):
        """Filter by category."""
        return self._query(["Category = ?"], [_clean(category)]) if _clean(category) else []

    def search_by_book_id(self, book_id):
        """Exact book ID search (at most one result)."""
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher):
        """Exact publisher search."""
        return self._query(["Publisher = ?"], [_clean(publisher)]) if _clean(publisher) else []

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. All supplied conditions must match."""
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(_clean(title))}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))
        return self._query(conditions, params)


book_service = BookService()
