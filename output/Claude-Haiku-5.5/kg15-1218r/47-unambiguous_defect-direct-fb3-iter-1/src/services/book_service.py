"""Book catalogue management, search and inventory maintenance."""

import sqlite3

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, query_one_tx, scalar_tx
from utils.logger import log_error, log_operation
from utils.validators import validator

SEARCH_MODES = {
    "title": "BookName",
    "author": "Auth",
    "category": "Category",
    "id": "BookId",
    "publisher": "Publisher",
}


def _opt(value):
    """Return a stripped string, or None for empty values."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _operator():
    return auth_service.current_student_id() or "system"


class BookService:
    """CRUD, search and inventory operations for books."""

    def validate_book_fields(self, book_name, auth, category, publisher, publish_time):
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ]
        if publish_time not in (None, ""):
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 parameters. Returns (bool success, str message)."""
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        ok, msg = self.validate_book_fields(book_name, auth, category, publisher, publish_time)
        if not ok:
            return False, msg
        stock = validator.parse_non_negative_int(num_storage if num_storage not in (None, "") else 0)
        if stock is None:
            return False, "Stock quantity must be a non-negative whole number."
        bid = str(book_id).strip()
        if self.get_book_by_id(bid) is not None:
            return False, "A book with this ID already exists. Use update to change its information."
        inserted = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (
                str(book_name).strip(), bid, str(auth).strip(),
                _opt(category), _opt(publisher), _opt(publish_time),
                stock, stock,
            ),
        )
        if not inserted:
            return False, "Adding the book failed due to a database error."
        log_operation("book_add", _operator(), f"added book {bid}, stock={stock}")
        return True, f"Book '{str(book_name).strip()}' ({bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return int(rows[0]["c"]) if rows else 0

    def search_books(self, mode, keyword):
        """Search by title (fuzzy), author, category, book ID or publisher (exact)."""
        column = SEARCH_MODES.get(str(mode or "").lower())
        text = str(keyword or "").strip()
        if column is None or not text:
            return []
        if column == "BookName":
            return db_manager.execute_query(
                "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
                (f"%{_escape_like(text)}%",),
            )
        return db_manager.execute_query(
            f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName, BookId", (text,)
        )

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        """Modify book information. None keeps a field; an empty string clears optional fields."""
        bid = str(book_id or "").strip()
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        assignments, params = [], []
        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
            assignments.append("BookName = ?")
            params.append(str(book_name).strip())
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            assignments.append("Auth = ?")
            params.append(str(auth).strip())
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            assignments.append("Category = ?")
            params.append(_opt(category))
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            assignments.append("Publisher = ?")
            params.append(_opt(publisher))
        if publish_time is not None:
            ok, msg = validator.validate_optional_date(publish_time)
            if not ok:
                return False, msg
            assignments.append("PublishTime = ?")
            params.append(_opt(publish_time))
        new_stock = None
        if num_storage is not None:
            new_stock = validator.parse_non_negative_int(num_storage)
            if new_stock is None:
                return False, "Stock quantity must be a non-negative whole number."
        if not assignments and new_stock is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                if new_stock is not None:
                    row = query_one_tx(
                        conn, "SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                    )
                    if row is None:
                        raise ValueError("Book not found.")
                    delta = new_stock - int(row["NumStorage"])
                    new_available = int(row["NumCanBorrow"]) + delta
                    if new_available < 0:
                        raise ValueError(
                            f"Stock cannot be set to {new_stock}: some copies are currently on loan or reserved."
                        )
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_stock, new_available]
                if assignments:
                    conn.execute(
                        f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ?",
                        tuple(params) + (bid,),
                    )
        except ValueError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("book_update", str(exc))
            return False, "Update failed due to a database error."
        log_operation("book_update", _operator(), f"updated book {bid}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no active loans or reservations."""
        bid = str(book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                book = query_one_tx(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise ValueError("Book not found.")
                active = scalar_tx(
                    conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )
                queued = scalar_tx(
                    conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                )
                if active or queued:
                    raise ValueError("Cannot delete this book: it has active loans or reservations.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except ValueError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("book_delete", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("book_delete", _operator(), f"deleted book {bid}")
        return True, f"Book {bid} has been deleted."

    def get_book_status(self, book_id):
        """Return book details with its loans and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND (ub.BorrowState = 1 OR ub.BookingState > 0) "
            "ORDER BY ub.BookingState, ub.BorrowTime",
            (bid,),
        )
        active = [r for r in rows if int(r["BorrowState"] or 0) == 1]
        queue = sorted(
            [r for r in rows if int(r["BookingState"] or 0) > 0],
            key=lambda r: int(r["BookingState"]),
        )
        if int(book["NumCanBorrow"] or 0) > 0:
            availability = "Available"
        else:
            availability = "All copies on loan"
        if int(book["NumStorage"] or 0) < LOW_STOCK_THRESHOLD:
            availability += " (low stock)"
        return {
            "book": book,
            "active_loans": active,
            "reservation_queue": queue,
            "availability": availability,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (threshold,),
        )


book_service = BookService()
