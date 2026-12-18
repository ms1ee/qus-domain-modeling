"""Book management: CRUD operations, multi-condition search and status queries."""
import sqlite3

from services.auth_service import auth_service
from services.errors import BusinessError
from utils.database import db_manager, fetch_one, run
from utils.logger import log_error, log_operation
from utils.validators import validator

SEARCH_CRITERIA = {
    "title": ("BookName LIKE ? ESCAPE '\\'", True),
    "author": ("Auth = ?", False),
    "category": ("Category = ?", False),
    "id": ("BookId = ?", False),
    "publisher": ("Publisher = ?", False),
}


def _text(value):
    return "" if value is None else str(value).strip()


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a new book. Duplicate book IDs are rejected. Returns (bool, str)."""
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        cat = _text(category)
        pub = _text(publisher)
        pub_time = _text(publish_time)
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_time),
            validator.validate_stock(stock_text),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(stock_text)

        try:
            with db_manager.transaction() as conn:
                run(
                    conn,
                    """INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime,
                                         NumStorage, NumCanBorrow, NumBookinged)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                    (name, bid, author, cat or None, pub or None, pub_time or None, stock, stock),
                )
        except sqlite3.IntegrityError:
            return False, f"Book ID '{bid}' already exists. Use 'Update book' to modify it."
        except sqlite3.Error as exc:
            log_error("add_book", str(exc))
            return False, "Adding the book failed due to a database error."

        log_operation("BOOK_ADD", auth_service.operator_id(), f"book={bid} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def list_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a value; empty string clears optional fields."""
        bid = _text(book_id)
        current = self.get_book_by_id(bid)
        if current is None:
            return False, f"Book '{bid}' was not found."

        new = dict(current)
        if book_name is not None:
            ok, error = validator.validate_book_name(book_name)
            if not ok:
                return False, error
            new["BookName"] = _text(book_name)
        if auth is not None:
            ok, error = validator.validate_author(auth)
            if not ok:
                return False, error
            new["Auth"] = _text(auth)
        if category is not None:
            ok, error = validator.validate_category(category)
            if not ok:
                return False, error
            new["Category"] = _text(category) or None
        if publisher is not None:
            ok, error = validator.validate_publisher(publisher)
            if not ok:
                return False, error
            new["Publisher"] = _text(publisher) or None
        if publish_time is not None:
            ok, error = validator.validate_optional_date(publish_time)
            if not ok:
                return False, error
            new["PublishTime"] = _text(publish_time) or None
        if num_storage is not None:
            stock_text = str(num_storage).strip()
            ok, error = validator.validate_stock(stock_text)
            if not ok:
                return False, error
            stock = int(stock_text)
            reserved = int(current["NumBookinged"] or 0)
            if stock < reserved:
                return False, f"Stock cannot be lower than the current number of reservations ({reserved})."
            delta = stock - int(current["NumStorage"] or 0)
            new_can_borrow = int(current["NumCanBorrow"] or 0) + delta
            if new_can_borrow < 0:
                return False, "Stock cannot be reduced below the number of copies currently available."
            new["NumStorage"] = stock
            new["NumCanBorrow"] = new_can_borrow

        try:
            with db_manager.transaction() as conn:
                run(
                    conn,
                    """UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, PublishTime = ?,
                                       NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP
                       WHERE BookId = ?""",
                    (new["BookName"], new["Auth"], new["Category"], new["Publisher"], new["PublishTime"],
                     new["NumStorage"], new["NumCanBorrow"], bid),
                )
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."

        log_operation("BOOK_UPDATE", auth_service.operator_id(), f"book={bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Books on loan or with reservations cannot be deleted. Returns (bool, str)."""
        bid = _text(book_id)
        title = bid
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError(f"Book '{bid}' was not found.")
                title = book["BookName"]
                loans = int(fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )["c"])
                if loans > 0:
                    raise BusinessError(f"Cannot delete: {loans} copy(ies) are currently on loan.")
                queued = int(fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                )["c"])
                if queued > 0:
                    raise BusinessError("Cannot delete: the book has active reservations.")
                run(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."

        log_operation("BOOK_DELETE", auth_service.operator_id(), f"deleted book={bid}")
        return True, f"Book '{title}' (ID: {bid}) has been deleted."

    @staticmethod
    def _escape_like(keyword):
        return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def search_books(self, criterion, keyword):
        """Search books. criterion: title (fuzzy), author, category, id, publisher (exact)."""
        if criterion not in SEARCH_CRITERIA:
            return []
        text = _text(keyword)
        if not text:
            return []
        clause, fuzzy = SEARCH_CRITERIA[criterion]
        value = f"%{self._escape_like(text)}%" if fuzzy else text
        return db_manager.execute_query(
            f"SELECT * FROM book WHERE {clause} ORDER BY BookName, BookId", (value,)
        )

    def get_book_status(self, book_id):
        """Return detailed book information with its loan and reservation status, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        records = db_manager.execute_query(
            """
            SELECT u.StudentId, s.Name, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState
            FROM user_book u
            JOIN user s ON s.StudentId = u.StudentId
            WHERE u.BookId = ?
            ORDER BY u.BorrowTime, u.StudentId
            """,
            (book["BookId"],),
        )
        on_loan = [r for r in records if int(r["BorrowState"] or 0) == 1]
        queue = sorted(
            (r for r in records if int(r["BookingState"] or 0) > 0),
            key=lambda r: int(r["BookingState"]),
        )
        return {
            "book": book,
            "available": int(book["NumCanBorrow"] or 0),
            "on_loan": on_loan,
            "queue": queue,
        }


book_service = BookService()
