"""Book catalogue management: add, query, update and delete books."""
import sqlite3

from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class BookService:
    UPDATABLE_FIELDS = {
        "book_name": "BookName",
        "auth": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
        "num_storage": "NumStorage",
    }

    def _actor(self):
        return auth_service.actor_id()

    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 fields. Returns (success, message)."""
        for valid, msg in (
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(num_storage if num_storage not in (None, "") else 0),
        ):
            if not valid:
                return False, msg
        title = str(book_name).strip()
        bid = str(book_id).strip()
        author = str(auth).strip()
        cat = _clean(category)
        pub = _clean(publisher)
        pub_date = _clean(publish_time)
        stock = int(str(num_storage).strip() or 0) if num_storage not in (None, "") else 0

        if self.get_book_by_id(bid) is not None:
            return False, f"A book with ID '{bid}' already exists."
        rowcount = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (title, bid, author, cat, pub, pub_date, stock, stock),
        )
        if rowcount != 1:
            return False, "Failed to add the book due to a database error."
        log_operation("add_book", self._actor(), f"book={bid}")
        return True, f"Book '{title}' (ID: {bid}) added successfully. Stock: {stock}."

    def update_book(self, book_id, **changes):
        """Update selected fields. Keyword arguments set to None are left unchanged.
        Optional text fields set to '' are cleared. Returns (success, message)."""
        bid = str(book_id or "").strip()
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."

        checks = {
            "book_name": validator.validate_book_title,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_optional_date,
            "num_storage": validator.validate_stock,
        }
        updates = {}
        for key, value in changes.items():
            if value is None:
                continue
            if key not in checks:
                return False, f"Unknown field: {key}"
            valid, msg = checks[key](value)
            if not valid:
                return False, msg
            updates[key] = value
        if not updates:
            return False, "No changes were specified."

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                assignments = []
                params = []
                for key, value in updates.items():
                    column = self.UPDATABLE_FIELDS[key]
                    if key == "num_storage":
                        new_stock = int(str(value).strip())
                        old_stock = int(row["NumStorage"] or 0)
                        new_available = int(row["NumCanBorrow"] or 0) + (new_stock - old_stock)
                        new_available = max(0, min(new_available, new_stock))
                        assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                        params.extend([new_stock, new_available])
                        continue
                    text = str(value).strip()
                    stored = text if text else None
                    assignments.append(f"{column} = ?")
                    params.append(stored)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params))
            log_operation("update_book", self._actor(), f"book={bid} fields={','.join(updates)}")
            return True, "Book information updated successfully. Changes are confirmed in the database."
        except (sqlite3.Error, ValueError) as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."

    def count_active_loans(self, book_id):
        return db_manager.scalar(
            "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1",
            (str(book_id or "").strip(),),
            default=0,
        )

    def delete_book(self, book_id):
        """Delete a book. The caller must confirm first. Returns (success, message)."""
        bid = str(book_id or "").strip()
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, f"Book '{bid}' was not found."
                loans = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                if loans:
                    return False, f"Cannot delete: {loans} copy(ies) are currently on loan. Wait for returns first."
                title = row["BookName"]
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
            log_operation("delete_book", self._actor(), f"book={bid}")
            return True, f"Book '{title}' (ID: {bid}) has been deleted."
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "A database error occurred while deleting the book."


book_service = BookService()
