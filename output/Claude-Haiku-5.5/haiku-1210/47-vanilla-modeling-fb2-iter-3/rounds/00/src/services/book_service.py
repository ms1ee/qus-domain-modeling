"""Book catalogue and inventory management service."""
import sqlite3

from models.book import Book
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _operator() -> str:
    return auth_service.current_student_id() or "system"


class BookService:
    def get_book_by_id(self, book_id) -> Book | None:
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list[Book]:
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0) -> tuple[bool, str]:
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        ptime = _clean(publish_time)
        stock_text = _clean(num_storage) or "0"
        checks = [
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_publish_time(ptime),
            validator.validate_stock(stock_text),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        stock = int(stock_text)
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,))
                if cur.fetchone() is not None:
                    raise BusinessRuleError(f"Book ID '{bid}' already exists.")
                cur.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat or None, pub or None, ptime or None, stock, stock),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BOOK_ADD", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_ADD", _operator(), f"Added book {bid} ('{name}', stock {stock})")
        return True, f"Book '{name}' (ID: {bid}) added successfully with stock {stock}."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None) -> tuple[bool, str]:
        current = self.get_book_by_id(book_id)
        if current is None:
            return False, "Book not found."
        name = current.title if book_name is None else _clean(book_name)
        author = current.author if auth is None else _clean(auth)
        cat = (current.category or "") if category is None else _clean(category)
        pub = (current.publisher or "") if publisher is None else _clean(publisher)
        ptime = (current.publish_time or "") if publish_time is None else _clean(publish_time)
        total_text = str(current.stock_quantity) if num_storage is None else _clean(num_storage)
        checks = [
            validator.validate_book_title(name),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_publish_time(ptime),
            validator.validate_stock(total_text),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        total = int(total_text)
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT * FROM book WHERE BookId = ?", (current.book_id,))
                row = cur.fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                on_loan = int(row["NumStorage"] or 0) - int(row["NumCanBorrow"] or 0)
                reserved = int(row["NumBookinged"] or 0)
                if total < on_loan:
                    raise BusinessRuleError(
                        f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                if total < reserved:
                    raise BusinessRuleError(
                        f"Stock cannot be lower than the {reserved} pending reservations.")
                cur.execute(
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, PublishTime = ?, "
                    "NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (name, author, cat or None, pub or None, ptime or None,
                     total, total - on_loan, current.book_id),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BOOK_UPDATE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_UPDATE", _operator(), f"Updated book {current.book_id}")
        return True, f"Book '{current.book_id}' updated successfully."

    def delete_book(self, book_id) -> tuple[bool, str]:
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,))
                if cur.fetchone() is None:
                    raise BusinessRuleError("Book not found.")
                cur.execute("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))
                if int(cur.fetchone()["c"]) > 0:
                    raise BusinessRuleError(
                        "This book has circulation records and cannot be deleted.")
                cur.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BOOK_DELETE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_DELETE", _operator(), f"Deleted book {bid}")
        return True, f"Book '{bid}' has been deleted."


book_service = BookService()
