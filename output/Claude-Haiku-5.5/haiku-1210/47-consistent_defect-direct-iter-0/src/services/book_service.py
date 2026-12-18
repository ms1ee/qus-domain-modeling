"""Book catalogue service: CRUD, multi-condition search, status and inventory fields."""
import sqlite3

from services.auth_service import auth_service
from utils.database import db_manager, fetch_count, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR = "A database error occurred. Please try again later."
BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _text(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book management and inventory maintenance."""

    def get_book_by_id(self, book_id):
        book_id = _text(book_id)
        if not book_id:
            return None
        rows = db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (book_id,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookId")

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return int(rows[0]["c"]) if rows else 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 information items. Returns (bool success, str message)."""
        book_name, book_id, auth = _text(book_name), _text(book_id), _text(auth)
        category, publisher, publish_time = _text(category), _text(publisher), _text(publish_time)
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_non_negative_int(num_storage),
        ]
        if category:
            checks.append(validator.validate_category(category))
        if publisher:
            checks.append(validator.validate_publisher(publisher))
        if publish_time:
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(_text(num_storage) or 0)
        try:
            with db_manager.transaction() as conn:
                exists = fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,))
                if exists is not None:
                    return False, f"Book ID '{book_id}' already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (book_name, book_id, auth, category or None, publisher or None,
                     publish_time or None, stock, stock))
        except sqlite3.Error as exc:
            log_error("add_book", str(exc))
            return False, DB_ERROR
        log_operation("add_book", auth_service.actor_id(), f"book={book_id} title={book_name}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a value; an empty string clears optional fields."""
        book_id = _text(book_id)
        current = self.get_book_by_id(book_id)
        if current is None:
            return False, f"Book '{book_id}' does not exist."
        assignments, params = [], []

        def add(column, value):
            assignments.append(f"{column} = ?")
            params.append(value)

        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
            add("BookName", _text(book_name))
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            add("Auth", _text(auth))
        if category is not None:
            if _text(category):
                ok, msg = validator.validate_category(category)
                if not ok:
                    return False, msg
            add("Category", _text(category) or None)
        if publisher is not None:
            if _text(publisher):
                ok, msg = validator.validate_publisher(publisher)
                if not ok:
                    return False, msg
            add("Publisher", _text(publisher) or None)
        if publish_time is not None:
            if _text(publish_time):
                ok, msg = validator.validate_date(publish_time)
                if not ok:
                    return False, msg
            add("PublishTime", _text(publish_time) or None)
        if num_storage is not None:
            ok, msg = validator.validate_non_negative_int(num_storage)
            if not ok:
                return False, msg
            new_storage = int(_text(num_storage))
            total = int(current["NumStorage"] or 0)
            available = int(current["NumCanBorrow"] or 0)
            booked = int(current["NumBookinged"] or 0)
            on_loan = total - available
            if new_storage < booked:
                return False, f"Stock cannot be lower than the {booked} active reservation(s)."
            if new_storage < on_loan:
                return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
            add("NumStorage", new_storage)
            add("NumCanBorrow", new_storage - on_loan)
        if not assignments:
            return False, "No changes were provided."
        params.append(book_id)
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", params)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, DB_ERROR
        log_operation("update_book", auth_service.actor_id(), f"book={book_id}")
        return True, f"Book '{book_id}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. The menu asks for confirmation."""
        book_id = _text(book_id)
        if not book_id:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, f"Book '{book_id}' does not exist."
                records = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?",
                                      (book_id,))
                if records:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, DB_ERROR
        log_operation("delete_book", auth_service.actor_id(), f"book={book_id}")
        return True, f"Book '{book['BookName']}' (ID: {book_id}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions, params = [], []
        if _text(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_text(title))}%")
        if _text(author):
            conditions.append("Auth = ?")
            params.append(_text(author))
        if _text(category):
            conditions.append("Category = ?")
            params.append(_text(category))
        if _text(book_id):
            conditions.append("BookId = ?")
            params.append(_text(book_id))
        if _text(publisher):
            conditions.append("Publisher = ?")
            params.append(_text(publisher))
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def get_book_status(self, book_id):
        """Return book details with current borrowers and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ur.StudentId, u.Name, ur.BorrowTime FROM user_book ur "
            "LEFT JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime",
            (book["BookId"],))
        reservations = db_manager.execute_query(
            "SELECT ur.StudentId, u.Name, ur.BookingState AS QueuePosition, ur.BorrowTime AS RequestDate "
            "FROM user_book ur LEFT JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 "
            "ORDER BY ur.BookingState", (book["BookId"],))
        on_loan = int(book["NumStorage"] or 0) - int(book["NumCanBorrow"] or 0)
        return {"book": book, "loans": loans, "reservations": reservations, "on_loan": on_loan}


book_service = BookService()
