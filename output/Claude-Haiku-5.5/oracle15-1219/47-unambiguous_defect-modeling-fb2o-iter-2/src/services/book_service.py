"""Book information management: CRUD, multi-condition search, and status queries."""
import sqlite3
from datetime import date

from models.book import Book
from services.auth_service import get_actor_id
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

MAX_STOCK = 100000
DB_ERROR = "A database error occurred. Please try again later."

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _to_int(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if text == "":
        return 0
    try:
        return int(text)
    except ValueError:
        return None


def _normalize_date(value):
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return _clean(value)


class BookService:
    def get_book_by_id(self, book_id):
        book_id = _clean(book_id)
        if not book_id:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return self.search_books()

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _normalize_date(publish_time)

        ok, error = validator.validate_book_title(book_name)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        ok, error = validator.validate_author(auth)
        if not ok:
            return False, error
        if category is not None:
            ok, error = validator.validate_category(category)
            if not ok:
                return False, error
        if publisher is not None:
            ok, error = validator.validate_publisher(publisher)
            if not ok:
                return False, error
        if publish_time is not None:
            ok, error = validator.validate_date(publish_time)
            if not ok:
                return False, error

        stock = _to_int(num_storage)
        if stock is None or stock < 0 or stock > MAX_STOCK:
            return False, f"Stock quantity must be a non-negative integer (maximum {MAX_STOCK})."

        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID {book_id} already exists. Use the update function to modify its record."

        saved = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
        )
        if not saved:
            return False, DB_ERROR
        log_operation("add_book", get_actor_id(), f"book_id={book_id} copies={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def update_book(self, book_id, **changes):
        """Update book fields. Keyword names: book_name, auth, category, publisher,
        publish_time, num_storage. A value of None means 'no change'."""
        book_id = _clean(book_id) or ""
        unknown = [key for key in changes if key not in UPDATABLE_FIELDS]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}."
        result = (False, DB_ERROR)
        try:
            with db_manager.transaction() as conn:
                result = self._apply_update(conn, book_id, changes)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, DB_ERROR
        if result[0]:
            log_operation("update_book", get_actor_id(), f"book_id={book_id} fields={sorted(changes)}")
        return result

    def _apply_update(self, conn, book_id, changes):
        row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
        if row is None:
            return False, "Book not found."
        current = dict(row)
        new_values = {
            "BookName": current["BookName"],
            "Auth": current["Auth"],
            "Category": current["Category"],
            "Publisher": current["Publisher"],
            "PublishTime": current["PublishTime"],
            "NumStorage": current["NumStorage"],
        }
        checks = {
            "book_name": validator.validate_book_title,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_date,
        }
        for key, value in changes.items():
            if value is None:
                continue
            column = UPDATABLE_FIELDS[key]
            if key == "num_storage":
                stock = _to_int(value)
                if stock is None or stock < 0 or stock > MAX_STOCK:
                    return False, f"Stock quantity must be a non-negative integer (maximum {MAX_STOCK})."
                new_values[column] = stock
                continue
            normalized = _normalize_date(value) if key == "publish_time" else _clean(value)
            if normalized is not None or key in ("book_name", "auth"):
                ok, error = checks[key](normalized or "")
                if not ok:
                    return False, error
            new_values[column] = normalized

        new_storage = new_values["NumStorage"]
        borrowed = current["NumStorage"] - current["NumCanBorrow"]
        if new_storage < borrowed:
            return False, f"Stock cannot be lower than the {borrowed} copy(ies) currently on loan."
        if new_storage < current["NumBookinged"]:
            return False, f"Stock cannot be lower than the {current['NumBookinged']} pending reservation(s)."
        new_available = new_storage - borrowed

        conn.execute(
            "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, PublishTime = ?, "
            "NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (new_values["BookName"], new_values["Auth"], new_values["Category"],
             new_values["Publisher"], new_values["PublishTime"], new_storage,
             new_available, book_id),
        )
        return True, f"Book {book_id} updated successfully. Stock: {new_storage}, available: {new_available}."

    def delete_book(self, book_id):
        """Delete a book. Only books with no copies on loan and no reservations can be deleted.
        The menu asks for confirmation before calling this method."""
        book_id = _clean(book_id) or ""
        result = (False, DB_ERROR)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if row is None:
                    result = (False, "Book not found.")
                else:
                    active = conn.execute(
                        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                        (book_id,),
                    ).fetchone()["c"]
                    if active > 0:
                        result = (False, f"Cannot delete: {active} copy(ies) are currently on loan.")
                    elif row["NumBookinged"] > 0:
                        result = (False, "Cannot delete: the book has pending reservations.")
                    else:
                        conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
                        result = (True, f"Book {book_id} deleted successfully.")
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, DB_ERROR
        if result[0]:
            log_operation("delete_book", get_actor_id(), f"book_id={book_id}")
        return result

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches.
        Calling without arguments returns all books."""
        clauses = []
        params = []
        title = _clean(title)
        if title:
            clauses.append("BookName LIKE ?")
            params.append(f"%{title}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("Publisher", publisher), ("BookId", book_id)):
            value = _clean(value)
            if value:
                clauses.append(f"{column} = ?")
                params.append(value)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, tuple(params))]

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def search_by_id(self, book_id):
        books = self.search_books(book_id=book_id)
        return books[0] if books else None

    def get_book_status(self, book_id):
        """Detailed book information with current loans and reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        borrowers = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book.book_id,),
        )
        queue = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book.book_id,),
        )
        total_times = db_manager.scalar(
            "SELECT COUNT(*) FROM user_book WHERE BookId = ?", (book.book_id,)
        ) or 0
        return {"book": book, "borrowers": borrowers, "reservations": queue,
                "circulation_count": total_times}


book_service = BookService()
