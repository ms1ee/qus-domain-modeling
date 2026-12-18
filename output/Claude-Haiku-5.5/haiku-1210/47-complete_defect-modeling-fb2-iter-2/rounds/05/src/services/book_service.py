"""Book catalogue and inventory service."""
from models.entities import Book
from utils.database import db_failure, db_manager, guarded
from utils.logger import current_actor, log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _like_pattern(text):
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class BookService:
    """CRUD operations and multi-condition search for books."""

    def __init__(self):
        self._db = db_manager

    @guarded(db_failure)
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        title = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        category = _clean(category) or None
        publisher = _clean(publisher) or None
        publish_time = _clean(publish_time) or None
        stock_text = _clean(num_storage) or "0"
        checks = [
            validator.validate_book_title(title),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category or ""),
            validator.validate_publisher(publisher or ""),
            validator.validate_stock(stock_text),
        ]
        if publish_time:
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        stock = int(stock_text)
        self._db.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (title, bid, author, category, publisher, publish_time, stock, stock),
        )
        log_operation("BOOK_ADD", current_actor(), f"book_id={bid}, stock={stock}")
        return True, f"Book '{title}' (ID: {bid}) added successfully with {stock} copies."

    @guarded(lambda: None)
    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = self._db.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    @guarded(list)
    def get_all_books(self):
        rows = self._db.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    @guarded(list)
    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Combine any of the conditions with AND. Title is fuzzy; the rest are exact."""
        conditions = []
        params = []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(_like_pattern(_clean(title)))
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
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        rows = self._db.execute_query(sql, tuple(params))
        return [Book.from_row(row) for row in rows]

    @guarded(db_failure)
    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a field; '' clears an optional field."""
        bid = _clean(book_id)
        assignments = []
        params = []
        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
            assignments.append("BookName = ?")
            params.append(_clean(book_name))
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            assignments.append("Auth = ?")
            params.append(_clean(auth))
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            assignments.append("Category = ?")
            params.append(_clean(category) or None)
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            assignments.append("Publisher = ?")
            params.append(_clean(publisher) or None)
        if publish_time is not None:
            cleaned = _clean(publish_time)
            if cleaned:
                ok, msg = validator.validate_date(cleaned)
                if not ok:
                    return False, msg
            assignments.append("PublishTime = ?")
            params.append(cleaned or None)
        new_storage = None
        if num_storage is not None:
            ok, msg = validator.validate_stock(num_storage)
            if not ok:
                return False, msg
            new_storage = int(_clean(num_storage))
        if not assignments and new_storage is None:
            return False, "No changes were specified."
        with self._db.transaction() as conn:
            row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if row is None:
                return False, f"Book '{bid}' does not exist."
            if new_storage is not None:
                on_loan = row["NumStorage"] - row["NumCanBorrow"]
                if new_storage < on_loan:
                    return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                if new_storage < row["NumBookinged"]:
                    return False, f"Stock cannot be lower than the {row['NumBookinged']} pending reservations."
                assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                params.extend([new_storage, new_storage - on_loan])
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            conn.execute(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                (*params, bid),
            )
        log_operation("BOOK_UPDATE", current_actor(), f"book_id={bid}")
        return True, f"Book '{bid}' updated successfully."

    @guarded(db_failure)
    def delete_book(self, book_id):
        """Delete a book with its history. Refused while copies are on loan or reserved."""
        bid = _clean(book_id)
        with self._db.transaction() as conn:
            row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            if row is None:
                return False, f"Book '{bid}' does not exist."
            active = conn.execute(
                "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (bid,),
            ).fetchone()[0]
            if active:
                return False, f"Cannot delete: {active} loan(s) or reservation(s) are still active."
            conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
            title = row["BookName"]
        log_operation("BOOK_DELETE", current_actor(), f"book_id={bid}")
        return True, f"Book '{title}' (ID: {bid}) was deleted."


book_service = BookService()
