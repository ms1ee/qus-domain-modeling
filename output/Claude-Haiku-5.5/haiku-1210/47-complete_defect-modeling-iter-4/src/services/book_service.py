"""Book information management, search and inventory service."""
import sqlite3

from models.book import Book
from services.auth_service import auth_service
from services.inventory import refresh_inventory
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")

_UPDATABLE = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _first_error(results):
    for ok, err in results:
        if not ok:
            return err
    return None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _operator():
    user = auth_service.current_user
    return user.student_id if user else "system"


class BookService:
    """Provides CRUD, search and status operations for books."""

    def _validate_field(self, key, value):
        if key == "book_name":
            return validator.validate_book_title(value)
        if key == "auth":
            return validator.validate_author(value)
        if key == "num_storage":
            return validator.validate_stock(value)
        if _clean(value) == "":
            return True, ""
        if key == "category":
            return validator.validate_category(value)
        if key == "publisher":
            return validator.validate_publisher(value)
        if key == "publish_time":
            return validator.validate_date(value)
        return False, f"Field '{key}' cannot be updated."

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        results = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
        ]
        if _clean(category):
            results.append(validator.validate_category(category))
        if _clean(publisher):
            results.append(validator.validate_publisher(publisher))
        if _clean(publish_time):
            results.append(validator.validate_date(publish_time))
        stock_value = 0 if num_storage is None or _clean(num_storage) == "" else num_storage
        results.append(validator.validate_stock(stock_value))
        err = _first_error(results)
        if err:
            return False, err
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists."
        stock = int(_clean(stock_value))
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (_clean(book_name), bid, _clean(auth), _clean(category) or None,
                 _clean(publisher) or None, _clean(publish_time) or None, stock, stock),
            )
        except sqlite3.Error:
            return False, "Adding the book failed due to a database error."
        log_operation("add_book", _operator(), f"book={bid} stock={stock}")
        return True, f"Book '{_clean(book_name)}' (ID: {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return rows[0]["c"] if rows else 0

    def update_book(self, book_id, **changes):
        """Update allowed fields of a book. Inventory is recomputed after the change."""
        bid = _clean(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        if not changes:
            return False, "No changes were provided."
        assignments, params = [], []
        for key, value in changes.items():
            column = _UPDATABLE.get(key)
            if column is None:
                return False, f"Field '{key}' cannot be updated."
            ok, err = self._validate_field(key, value)
            if not ok:
                return False, err
            if key == "num_storage":
                value = int(_clean(value))
            else:
                value = _clean(value) or None
            assignments.append(f"{column} = ?")
            params.append(value)
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    return False, "Book not found."
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                             tuple(params) + (bid,))
                refresh_inventory(bid, conn)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        log_operation("update_book", _operator(), f"book={bid} fields={','.join(changes)}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book with its circulation records. Books currently on loan cannot be deleted."""
        bid = _clean(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    return False, "Book not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,)).fetchone()["c"]
                if active:
                    return False, f"Cannot delete: {active} copy(ies) are currently on loan."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_book", _operator(), f"book={bid}")
        return True, f"Book {bid} deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields match exactly. All given conditions are ANDed."""
        clauses, params = [], []
        title_text = _clean(title)
        if title_text:
            if not validator.validate_search_text(title_text)[0]:
                return []
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title_text)}%")
        exact = [("Auth", author), ("Category", category), ("BookId", book_id), ("Publisher", publisher)]
        for column, value in exact:
            text = _clean(value)
            if text:
                if not validator.validate_search_text(text)[0]:
                    return []
                clauses.append(f"{column} = ?")
                params.append(text)
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, tuple(params))]

    def get_book_status(self, book_id):
        """Return book details with current loans, reservation queue and circulation count."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book.book_id,))
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.BookingState FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book.book_id,))
        count_rows = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0",
            (book.book_id,))
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "total_circulations": count_rows[0]["c"] if count_rows else 0,
        }


book_service = BookService()
