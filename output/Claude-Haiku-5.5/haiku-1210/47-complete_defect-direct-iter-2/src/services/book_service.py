"""Book information service: CRUD, multi-condition search and inventory maintenance."""
import sqlite3

from services.common import ACTIVE_LOAN_SQL, ACTIVE_RESERVATION_SQL, clean_text, current_actor
from utils.database import TransactionAbort, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)
DB_ERROR_MESSAGE = "A database error occurred. Please try again."


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Maintains book records. Stock semantics:

    - NumStorage: copies currently on the shelf (decreases on borrow, increases on return).
    - NumCanBorrow: copies available for loan (kept equal to NumStorage).
    - NumBookinged: active reservations in the queue.
    - Total copies = NumStorage + copies on loan. update_book() sets the total copies.
    """

    def _validate_fields(self, name, bid, author, category, publisher, publish_time):
        checks = (
            validator.validate_book_id(bid),
            validator.validate_book_name(name),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        return True, ""

    @staticmethod
    def _parse_stock(value):
        text = "0" if value is None else clean_text(value)
        if text == "":
            text = "0"
        ok, msg = validator.validate_non_negative_int(text)
        if not ok:
            return False, 0, msg
        return True, int(text), ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book. Returns (bool success, str message)."""
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category)
        pub = clean_text(publisher)
        ptime = clean_text(publish_time)
        ok, msg = self._validate_fields(name, bid, author, cat, pub, ptime)
        if not ok:
            return False, msg
        ok, stock, msg = self._parse_stock(num_storage)
        if not ok:
            return False, msg
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat or None, pub or None, ptime or None, stock, stock),
        )
        if not ok:
            return False, "Failed to add the book. Please check the system log."
        log_operation("add book", current_actor(), f"book_id={bid} title={name} copies={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Blank criteria are ignored.

        title: fuzzy (partial, case-insensitive) match; others are exact matches.
        """
        conditions, params = [], []
        keyword = clean_text(title)
        if keyword:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append("%" + _escape_like(keyword) + "%")
        value = clean_text(author)
        if value:
            conditions.append("Auth = ?")
            params.append(value)
        value = clean_text(category)
        if value:
            conditions.append("Category = ?")
            params.append(value)
        value = clean_text(book_id)
        if value:
            conditions.append("BookId = ?")
            params.append(value)
        value = clean_text(publisher)
        if value:
            conditions.append("Publisher = ?")
            params.append(value)
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book{where} ORDER BY BookName, BookId", tuple(params)
        )

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged; '' clears optional text fields.

        num_storage sets the TOTAL number of copies; the on-shelf stock is adjusted accordingly.
        """
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        assignments, params = [], []
        if book_name is not None:
            value = clean_text(book_name)
            ok, msg = validator.validate_book_name(value)
            if not ok:
                return False, msg
            assignments.append("BookName = ?")
            params.append(value)
        if auth is not None:
            value = clean_text(auth)
            ok, msg = validator.validate_author(value)
            if not ok:
                return False, msg
            assignments.append("Auth = ?")
            params.append(value)
        if category is not None:
            value = clean_text(category)
            ok, msg = validator.validate_category(value)
            if not ok:
                return False, msg
            assignments.append("Category = ?")
            params.append(value or None)
        if publisher is not None:
            value = clean_text(publisher)
            ok, msg = validator.validate_publisher(value)
            if not ok:
                return False, msg
            assignments.append("Publisher = ?")
            params.append(value or None)
        if publish_time is not None:
            value = clean_text(publish_time)
            ok, msg = validator.validate_optional_date(value)
            if not ok:
                return False, msg
            assignments.append("PublishTime = ?")
            params.append(value or None)
        new_total = None
        if num_storage is not None:
            ok, new_total, msg = self._parse_stock(num_storage)
            if not ok:
                return False, msg
        if not assignments and new_total is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                if new_total is not None:
                    row = conn.execute(
                        "SELECT NumStorage FROM book WHERE BookId = ?", (bid,)
                    ).fetchone()
                    if row is None:
                        raise TransactionAbort("Book not found.")
                    on_loan = conn.execute(
                        f"SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND {ACTIVE_LOAN_SQL}", (bid,)
                    ).fetchone()["c"]
                    new_storage = new_total - on_loan
                    if new_storage < 0:
                        raise TransactionAbort(
                            f"Total copies cannot be less than the {on_loan} copies currently on loan."
                        )
                    assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([new_storage, new_storage])
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    tuple(params + [bid]),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, DB_ERROR_MESSAGE
        log_operation("update book", current_actor(), f"book_id={bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book and its history. Refused while loans or reservations are active."""
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                busy = conn.execute(
                    f"SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                    f"AND (({ACTIVE_LOAN_SQL}) OR ({ACTIVE_RESERVATION_SQL}))",
                    (bid,),
                ).fetchone()["c"]
                if busy:
                    raise TransactionAbort("Cannot delete: the book has active loans or reservations.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except TransactionAbort as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, DB_ERROR_MESSAGE
        log_operation("delete book", current_actor(), f"book_id={bid}")
        return True, f"Book '{bid}' has been deleted."


book_service = BookService()
