"""Book catalogue management and inventory fields."""
import sqlite3

from models.book import Book
from services.auth_service import current_actor
from utils.database import BusinessError, db_manager, fetch_rows
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

DB_ERROR_MSG = "A database error occurred. Please try again later."

UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}

SEARCH_COLUMNS = {
    "author": "Auth",
    "category": "Category",
    "id": "BookId",
    "publisher": "Publisher",
}


class BookService:
    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(r) for r in rows]

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return rows[0]["c"] if rows else 0

    @staticmethod
    def _validate_fields(book_name, book_id, auth, category, publisher, publish_time):
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ]
        if clean_text(publish_time):
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return msg
        return None

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category) or None
        pub = clean_text(publisher) or None
        pt = clean_text(publish_time) or None
        err = self._validate_fields(name, bid, author, cat, pub, pt)
        if err:
            return False, err
        stock = validator.to_non_negative_int(0 if num_storage is None else num_storage)
        if stock is None:
            return False, "Stock quantity must be a non-negative integer."
        try:
            with db_manager.transaction() as conn:
                if fetch_rows(conn, "SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessError(
                        f"Book ID '{bid}' already exists. The book was not added; "
                        "use Update to modify the existing record.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pt, stock, stock),
                )
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BOOK_ADD", str(exc))
            return False, DB_ERROR_MSG
        log_operation("BOOK_ADD", current_actor(), f"book={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with stock {stock}."

    def update_book(self, book_id, **changes):
        bid = clean_text(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        updates = {}
        for key, value in changes.items():
            if key not in UPDATABLE_COLUMNS:
                return False, f"Unknown book field: {key}"
            if value is None:
                continue
            if key == "book_name":
                ok, msg = validator.validate_book_title(value)
                v = clean_text(value)
            elif key == "auth":
                ok, msg = validator.validate_author(value)
                v = clean_text(value)
            elif key == "category":
                ok, msg = validator.validate_category(value)
                v = clean_text(value) or None
            elif key == "publisher":
                ok, msg = validator.validate_publisher(value)
                v = clean_text(value) or None
            elif key == "publish_time":
                v = clean_text(value) or None
                ok, msg = (True, "") if v is None else validator.validate_date(v)
            else:  # num_storage
                v = validator.to_non_negative_int(value)
                ok, msg = (True, "") if v is not None else (False, "Stock quantity must be a non-negative integer.")
            if not ok:
                return False, msg
            updates[key] = v
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                rows = fetch_rows(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError(f"Book ID '{bid}' does not exist.")
                old = rows[0]
                parts, params = [], []
                for key, value in updates.items():
                    parts.append(f"{UPDATABLE_COLUMNS[key]} = ?")
                    params.append(value)
                if "num_storage" in updates:
                    new_stock = updates["num_storage"]
                    delta = new_stock - old["NumStorage"]
                    new_can = max(0, min(old["NumCanBorrow"] + delta, new_stock))
                    parts.append("NumCanBorrow = ?")
                    params.append(new_can)
                parts.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(parts)} WHERE BookId = ?", params)
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BOOK_UPDATE", str(exc))
            return False, DB_ERROR_MSG
        log_operation("BOOK_UPDATE", current_actor(), f"book={bid} fields={','.join(updates)}")
        return True, f"Book '{bid}' updated successfully. Modified fields: {', '.join(updates)}."

    def delete_book(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                rows = fetch_rows(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError(f"Book ID '{bid}' does not exist.")
                active = fetch_rows(conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,))[0]["c"]
                reserved = fetch_rows(conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,))[0]["c"]
                if active or reserved:
                    raise BusinessError(
                        f"Cannot delete '{rows[0]['BookName']}': {active} active loan(s) and "
                        f"{reserved} pending reservation(s) exist. Resolve them first.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BOOK_DELETE", str(exc))
            return False, DB_ERROR_MSG
        log_operation("BOOK_DELETE", current_actor(), f"book={bid}")
        return True, f"Book '{bid}' deleted successfully."

    def search_books(self, field, keyword):
        """field: 'title' (fuzzy), 'author', 'category', 'id', 'publisher' (exact)."""
        kw = clean_text(keyword)
        if not kw:
            return []
        if field == "title":
            escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
                (f"%{escaped}%",))
        elif field in SEARCH_COLUMNS:
            column = SEARCH_COLUMNS[field]
            rows = db_manager.execute_query(
                f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName", (kw,))
        else:
            return []
        return [Book.from_row(r) for r in rows]


book_service = BookService()
