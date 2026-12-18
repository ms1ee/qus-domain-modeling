"""Book information management: CRUD, multi-condition search, status and inventory."""
import sqlite3
from datetime import datetime

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import db_manager, fetch_all
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."
UPDATABLE = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}
OPTIONAL_FIELDS = ("category", "publisher", "publish_time")


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _opt(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class BookService:
    @staticmethod
    def _check_field(key, value):
        if key == "book_name":
            return validator.validate_book_name(value)
        if key == "auth":
            return validator.validate_author(value)
        if key == "category":
            return validator.validate_category(value)
        if key == "publisher":
            return validator.validate_publisher(value)
        if key == "publish_time":
            return validator.validate_date(value)
        if key == "num_storage":
            return validator.validate_non_negative_int(value, "Stock quantity")
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        name = (book_name or "").strip()
        bid = (book_id or "").strip()
        author = (auth or "").strip()
        category = _opt(category)
        publisher = _opt(publisher)
        publish_time = _opt(publish_time)
        stock_text = "0" if num_storage in (None, "") else str(num_storage).strip()

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_non_negative_int(stock_text, "Stock quantity"),
        ]
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg

        stock = int(stock_text)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "A book with this ID already exists."
            now = _now()
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)",
                (name, bid, author, category, publisher, publish_time, stock, stock, now, now),
            )
        except sqlite3.IntegrityError:
            return False, "A book with this ID already exists."
        except sqlite3.Error as exc:
            log_error("add_book", str(exc))
            return False, DB_ERROR_MSG
        log_operation("add_book", auth_service.actor_id(), f"added book {bid}: {name}")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = (book_id or "").strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except sqlite3.Error:
            return []

    def count_books(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"])
        except (sqlite3.Error, IndexError, KeyError):
            return 0

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches. Conditions are ANDed."""
        conditions, params = [], []
        if title and title.strip():
            keyword = title.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{keyword}%")
        if author and author.strip():
            conditions.append("Auth = ?")
            params.append(author.strip())
        if category and category.strip():
            conditions.append("Category = ?")
            params.append(category.strip())
        if book_id and book_id.strip():
            conditions.append("BookId = ?")
            params.append(book_id.strip())
        if publisher and publisher.strip():
            conditions.append("Publisher = ?")
            params.append(publisher.strip())
        where = " AND ".join(conditions) if conditions else "1 = 1"
        try:
            return db_manager.execute_query(
                f"SELECT * FROM book WHERE {where} ORDER BY BookName, BookId", params
            )
        except sqlite3.Error:
            return []

    def update_book(self, book_id, **fields):
        """Update book fields. Keys: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = (book_id or "").strip()
        unknown = [key for key in fields if key not in UPDATABLE]
        if unknown:
            return False, f"Unsupported field(s): {', '.join(unknown)}"
        if not fields:
            return False, "No changes were provided."

        cleaned = {}
        for key, raw in fields.items():
            if key in OPTIONAL_FIELDS:
                value = _opt(raw)
                if value is not None:
                    ok, msg = self._check_field(key, value)
                    if not ok:
                        return False, msg
                cleaned[key] = value
            else:
                value = "" if raw is None else str(raw).strip()
                ok, msg = self._check_field(key, value)
                if not ok:
                    return False, msg
                cleaned[key] = int(value) if key == "num_storage" else value

        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                old = rows[0]
                sets, params = [], []
                for key, value in cleaned.items():
                    sets.append(f"{UPDATABLE[key]} = ?")
                    params.append(value)
                if "num_storage" in cleaned:
                    new_stock = cleaned["num_storage"]
                    delta = new_stock - int(old["NumStorage"] or 0)
                    new_available = max(0, min(new_stock, int(old["NumCanBorrow"] or 0) + delta))
                    sets.append("NumCanBorrow = ?")
                    params.append(new_available)
                sets.append("UpdateTime = ?")
                params.append(_now())
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", params)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, DB_ERROR_MSG
        log_operation("update_book", auth_service.actor_id(), f"updated book {bid}: {', '.join(cleaned)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = (book_id or "").strip()
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                count = fetch_all(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))[0]["c"]
                if count:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, DB_ERROR_MSG
        log_operation("delete_book", auth_service.actor_id(), f"deleted book {bid}")
        return True, f"Book {bid} has been deleted."

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is less than the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage ASC, BookName ASC",
                (int(threshold),),
            )
        except sqlite3.Error:
            return []

    def get_book_status(self, book_id):
        """Detailed book information with circulation status, or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime",
                (bid,),
            )
            queue = db_manager.execute_query(
                "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState",
                (bid,),
            )
            total = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)
            )[0]["c"]
        except sqlite3.Error:
            loans, queue, total = [], [], 0
        return {
            "book": book,
            "active_loans": loans,
            "reservations": queue,
            "total_records": total,
        }


book_service = BookService()
