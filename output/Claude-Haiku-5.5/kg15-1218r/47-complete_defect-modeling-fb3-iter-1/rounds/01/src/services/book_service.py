"""Book catalogue service: CRUD and multi-condition search."""

from models.book import Book
from services.errors import BusinessRuleError
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (bool success, str message)."""
        ok, msg = validator.validate_book_name(book_name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_author(auth)
        if not ok:
            return False, msg
        ok, msg = validator.validate_category(category)
        if not ok:
            return False, msg
        ok, msg = validator.validate_publisher(publisher)
        if not ok:
            return False, msg
        if _clean(publish_time) is not None:
            ok, msg = validator.validate_date(publish_time)
            if not ok:
                return False, msg
        stock_value = 0 if num_storage in (None, "") else num_storage
        ok, msg = validator.validate_non_negative_int(stock_value)
        if not ok:
            return False, msg

        bid = str(book_id).strip()
        stock = int(str(stock_value).strip())
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."

        rows = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
            (str(book_name).strip(), bid, str(auth).strip(), _clean(category), _clean(publisher),
             _clean(publish_time), stock, stock),
        )
        if rows != 1:
            return False, "Adding the book failed because of a database error."
        log_operation("add book", "admin", f"book={bid} title={str(book_name).strip()}")
        return True, f"Book '{str(book_name).strip()}' (ID {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the Book with the given ID, or None."""
        bid = _clean(book_id)
        if bid is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM book")
        return int(rows[0]["total"]) if rows else 0

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Search with any combination of criteria (combined with AND).

        title: fuzzy (partial) match; the other criteria are exact matches.
        """
        clauses, params = [], []
        title_text = _clean(title)
        if title_text:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title_text)}%")
        if _clean(author):
            clauses.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            clauses.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            clauses.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            clauses.append("Publisher = ?")
            params.append(_clean(publisher))
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def get_book_status(self, book_id):
        """Return details plus circulation status, or None if the book does not exist."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (book.book_id,),
        )
        reservations = db_manager.execute_query(
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState",
            (book.book_id,),
        )
        return {
            "book": book,
            "borrowers": [row["StudentId"] for row in loans],
            "reservations": [(row["StudentId"], row["BookingState"]) for row in reservations],
        }

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update fields of a book. None means unchanged; '' clears an optional field."""
        bid = _clean(book_id)
        if bid is None:
            return False, "Book ID is required."
        assignments, params = [], []
        new_storage = None
        if book_name is not None:
            ok, msg = validator.validate_book_name(book_name)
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
            params.append(_clean(category))
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            assignments.append("Publisher = ?")
            params.append(_clean(publisher))
        if publish_time is not None:
            if _clean(publish_time) is not None:
                ok, msg = validator.validate_date(publish_time)
                if not ok:
                    return False, msg
            assignments.append("PublishTime = ?")
            params.append(_clean(publish_time))
        if num_storage is not None:
            ok, msg = validator.validate_non_negative_int(num_storage)
            if not ok:
                return False, msg
            new_storage = int(str(num_storage).strip())
        if not assignments and new_storage is None:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                if new_storage is not None:
                    diff = new_storage - row["NumStorage"]
                    new_can_borrow = row["NumCanBorrow"] + diff
                    if new_can_borrow < 0:
                        raise BusinessRuleError(
                            "Stock cannot be reduced below the number of copies currently on loan."
                        )
                    assignments.append("NumStorage = ?")
                    params.append(new_storage)
                    assignments.append("NumCanBorrow = ?")
                    params.append(new_can_borrow)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    (*params, bid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except Exception as exc:
            log_error("update book", str(exc))
            return False, "Update failed because of a database error."
        log_operation("update book", "admin", f"book={bid} modified")
        return True, f"Book '{bid}' has been modified successfully."

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan. Returns (bool, message)."""
        bid = _clean(book_id)
        book = self.get_book_by_id(bid) if bid else None
        if book is None:
            return False, "Book not found."
        active = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
        )
        if active and active[0]["c"] > 0:
            return False, "Cannot delete this book: copies are currently on loan."
        rows = db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        if rows != 1:
            return False, "Deletion failed because of a database error."
        log_operation("delete book", "admin", f"book={bid} deleted")
        return True, f"Book '{book.book_name}' (ID {bid}) has been deleted."


book_service = BookService()
