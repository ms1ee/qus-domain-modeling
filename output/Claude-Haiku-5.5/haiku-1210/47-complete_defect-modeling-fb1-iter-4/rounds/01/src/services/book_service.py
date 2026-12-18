"""Book management: CRUD, multi-condition search, inventory and circulation status."""
import sqlite3

from models.book import Book
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

SEARCH_FIELDS = ("title", "author", "category", "id", "publisher")
SEARCH_COLUMNS = {"author": "Auth", "category": "Category", "id": "BookId", "publisher": "Publisher"}
UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class BookService:
    def _operator(self):
        return auth_service.current_user

    def _db_error(self, operation, exc):
        log_error(operation, str(exc))
        return False, "A database error occurred. Please try again later."

    def get_book_by_id(self, book_id):
        if not book_id:
            return None
        rows = db_manager.execute_query(
            "SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(row) for row in rows]

    def search_books(self, field, keyword):
        """Search books. field: title (fuzzy), author, category, id, publisher (exact)."""
        field = str(field or "").lower()
        if field not in SEARCH_FIELDS:
            raise ValueError("Unsupported search field.")
        keyword = str(keyword or "").strip()
        if not keyword:
            return []
        if field == "title":
            escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            sql = "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName"
            params = (f"%{escaped}%",)
        else:
            column = SEARCH_COLUMNS[field]
            sql = f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName"
            params = (keyword,)
        rows = db_manager.execute_query(sql, params)
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all descriptive fields. Returns (success, message)."""
        book_name = (book_name or "").strip()
        book_id = (book_id or "").strip()
        auth = (auth or "").strip()
        ok, message = validator.validate_book_name(book_name)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        ok, message = validator.validate_author(auth)
        if not ok:
            return False, message
        category = _optional(category)
        publisher = _optional(publisher)
        publish_time = _optional(publish_time)
        ok, message = validator.validate_category(category)
        if not ok:
            return False, message
        ok, message = validator.validate_publisher(publisher)
        if not ok:
            return False, message
        if publish_time is not None:
            ok, message = validator.validate_date(publish_time)
            if not ok:
                return False, message
        stock_input = 0 if num_storage in (None, "") else num_storage
        ok, message = validator.validate_stock(stock_input)
        if not ok:
            return False, message
        stock = int(str(stock_input).strip())
        try:
            with db_manager.transaction() as conn:
                exists = conn.execute("SELECT 1 FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if exists is not None:
                    return False, "Book ID already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (book_name, book_id, auth, category, publisher, publish_time, stock, stock))
        except sqlite3.IntegrityError:
            return False, "Book ID already exists."
        except sqlite3.Error as exc:
            return self._db_error("ADD_BOOK", exc)
        log_operation("ADD_BOOK", self._operator(), f"added book {book_id}: {book_name}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def update_book(self, book_id, **fields):
        """Update book fields. Stock changes adjust available copies. Returns (success, message)."""
        book_id = str(book_id or "").strip()
        if not fields:
            return False, "No changes were provided."
        for key, value in fields.items():
            if key not in UPDATABLE_COLUMNS:
                return False, f"Unknown field: {key}"
            if key == "book_name":
                ok, message = validator.validate_book_name(value)
            elif key == "auth":
                ok, message = validator.validate_author(value)
            elif key == "category":
                ok, message = validator.validate_category(_optional(value))
            elif key == "publisher":
                ok, message = validator.validate_publisher(_optional(value))
            elif key == "publish_time":
                value = _optional(value)
                ok, message = (validator.validate_date(value) if value is not None else (True, ""))
            else:
                ok, message = validator.validate_stock(value)
            if not ok:
                return False, message
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if row is None:
                    return False, "Book not found."
                current = Book.from_row(dict(row))
                assignments, params = [], []
                for key, value in fields.items():
                    column = UPDATABLE_COLUMNS[key]
                    if key == "num_storage":
                        new_total = int(str(value).strip())
                        delta = new_total - current.num_storage
                        new_available = current.num_can_borrow + delta
                        if new_available < 0:
                            return False, ("Stock cannot be reduced below the number of copies "
                                           "currently on loan.")
                        if current.num_bookinged > new_total:
                            return False, ("Stock cannot be lower than the number of pending "
                                           "reservations.")
                        assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                        params.extend([new_total, new_available])
                    elif key in ("category", "publisher", "publish_time"):
                        assignments.append(f"{column} = ?")
                        params.append(_optional(value))
                    else:
                        assignments.append(f"{column} = ?")
                        params.append(str(value).strip())
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(book_id)
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                             tuple(params))
        except ValueError:
            return False, "Invalid value supplied."
        except sqlite3.Error as exc:
            return self._db_error("UPDATE_BOOK", exc)
        log_operation("UPDATE_BOOK", self._operator(), f"updated book {book_id}")
        return True, f"Book '{book_id}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Refused while it has active loans or reservations."""
        book_id = str(book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT 1 FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if row is None:
                    return False, "Book not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (book_id,)).fetchone()["c"]
                if active:
                    return False, "This book has active loans or reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (book_id,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            return self._db_error("DELETE_BOOK", exc)
        log_operation("DELETE_BOOK", self._operator(), f"deleted book {book_id}")
        return True, f"Book '{book_id}' has been deleted."

    def get_circulation_status(self, book_id):
        """Detailed circulation status for one book."""
        book_id = str(book_id or "").strip()
        count_rows = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (book_id,))
        loans = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime", (book_id,))
        reservations = db_manager.execute_query(
            "SELECT StudentId, BookingState AS QueueNumber, BorrowTime AS ReservedOn FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState", (book_id,))
        return {
            "circulation_count": int(count_rows[0]["c"]) if count_rows else 0,
            "active_loans": loans,
            "reservations": reservations,
        }


book_service = BookService()
