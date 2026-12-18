"""Book information management: CRUD, multi-condition search and inventory fields.

Several rows may share the same BookId (different editions/copies, PRD 2.6). Each row has a unique
BookKey; circulation records point at the BookKey that holds the copy.
"""

from models.book import Book
from models.loan import Loan
from services.user_service import current_actor
from utils.database import db_manager, db_safe, fetch_rows
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."

_LOAN_QUERY = ("SELECT ub.*, b.BookName AS BookName FROM user_book ub "
               "JOIN book b ON b.BookKey = ub.BookKey")


def _opt(value):
    text = "" if value is None else str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Service methods do not check permissions; menus check administrator rights before calling."""

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        ok, error = validator.validate_book_name(book_name)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        ok, error = validator.validate_author(auth)
        if not ok:
            return False, error
        ok, error = validator.validate_category(category)
        if not ok:
            return False, error
        ok, error = validator.validate_publisher(publisher)
        if not ok:
            return False, error
        ok, error = validator.validate_optional_date(publish_time)
        if not ok:
            return False, error
        ok, error = validator.validate_non_negative_int(num_storage)
        if not ok:
            return False, error

        name = str(book_name).strip()
        bid = str(book_id).strip()
        author = str(auth).strip()
        stock = validator.parse_int(num_storage)
        existing = self.get_all_books_by_id(bid)
        db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, _opt(category), _opt(publisher), _opt(publish_time), stock, stock))
        log_operation("BOOK_ADD", current_actor(), f"added book {bid} '{name}' stock={stock}")
        note = " (another edition of this book ID)" if existing else ""
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies{note}."

    @db_safe(default=list)
    def get_all_books_by_id(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ? ORDER BY BookKey", (bid,))
        return [Book.from_row(row) for row in rows]

    @db_safe(default=None)
    def get_book_by_id(self, book_id):
        """Return the first record for the book ID (or None)."""
        books = self.get_all_books_by_id(book_id)
        return books[0] if books else None

    @db_safe(default=list)
    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId, BookKey")
        return [Book.from_row(row) for row in rows]

    @db_safe(default=list)
    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; the other conditions are exact matches.
        Conditions are combined with AND; no conditions returns all books."""
        clauses, params = [], []
        if _opt(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(str(title).strip())}%")
        if _opt(author):
            clauses.append("Auth = ?")
            params.append(str(author).strip())
        if _opt(category):
            clauses.append("Category = ?")
            params.append(str(category).strip())
        if _opt(book_id):
            clauses.append("BookId = ?")
            params.append(str(book_id).strip())
        if _opt(publisher):
            clauses.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId, BookKey"
        rows = db_manager.execute_query(sql, params)
        return [Book.from_row(row) for row in rows]

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Descriptive fields apply to every record with this book ID; stock applies to the first record."""
        bid = "" if book_id is None else str(book_id).strip()
        changed = []
        with db_manager.transaction() as conn:
            rows = fetch_rows(conn, "SELECT * FROM book WHERE BookId = ? ORDER BY BookKey", (bid,))
            if not rows:
                return False, "Book not found."
            primary = Book.from_row(rows[0])
            assignments, params = [], []
            if book_name is not None:
                ok, error = validator.validate_book_name(book_name)
                if not ok:
                    return False, error
                assignments.append("BookName = ?")
                params.append(str(book_name).strip())
                changed.append("title")
            if auth is not None:
                ok, error = validator.validate_author(auth)
                if not ok:
                    return False, error
                assignments.append("Auth = ?")
                params.append(str(auth).strip())
                changed.append("author")
            if category is not None:
                ok, error = validator.validate_category(category)
                if not ok:
                    return False, error
                assignments.append("Category = ?")
                params.append(_opt(category))
                changed.append("category")
            if publisher is not None:
                ok, error = validator.validate_publisher(publisher)
                if not ok:
                    return False, error
                assignments.append("Publisher = ?")
                params.append(_opt(publisher))
                changed.append("publisher")
            if publish_time is not None:
                ok, error = validator.validate_optional_date(publish_time)
                if not ok:
                    return False, error
                assignments.append("PublishTime = ?")
                params.append(_opt(publish_time))
                changed.append("publish time")
            stock_values = None
            if num_storage is not None:
                ok, error = validator.validate_non_negative_int(num_storage)
                if not ok:
                    return False, error
                new_total = validator.parse_int(num_storage)
                checked_out = primary.num_storage - primary.num_can_borrow
                new_available = new_total - checked_out
                if new_available < 0:
                    return False, (f"Stock cannot be lower than the {checked_out} copy(ies) "
                                   f"currently on loan.")
                if primary.num_booked > new_total:
                    return False, (f"Stock cannot be lower than the {primary.num_booked} pending "
                                   f"reservation(s).")
                stock_values = (new_total, new_available)
                changed.append("stock")
            if not assignments and stock_values is None:
                return False, "No changes were specified."
            if assignments:
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                             tuple(params + [bid]))
            if stock_values is not None:
                conn.execute("UPDATE book SET NumStorage = ?, NumCanBorrow = ?, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE BookKey = ?",
                             (stock_values[0], stock_values[1], primary.book_key))
        log_operation("BOOK_UPDATE", current_actor(),
                      f"updated book {bid}: {', '.join(changed)}")
        return True, "Book information updated successfully."

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def delete_book(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        with db_manager.transaction() as conn:
            rows = fetch_rows(conn, "SELECT BookName FROM book WHERE BookId = ? ORDER BY BookKey LIMIT 1",
                              (bid,))
            if not rows:
                return False, "Book not found."
            records = conn.execute("SELECT COUNT(*) FROM user_book WHERE BookId = ?",
                                   (bid,)).fetchone()[0]
            if records:
                return False, ("Cannot delete: this book has circulation records "
                               "(borrow, return or reservation history).")
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("BOOK_DELETE", current_actor(), f"deleted book {bid}")
        return True, f"Book '{rows[0]['BookName']}' (ID: {bid}) deleted successfully."

    @db_safe(default=None)
    def get_book_status(self, book_id):
        """Return book details with active loans, reservations and history, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        rows = db_manager.execute_query(
            _LOAN_QUERY + " WHERE ub.BookId = ? ORDER BY ub.BorrowTime, ub.LoanId", (book.book_id,))
        loans = [Loan.from_row(row) for row in rows]
        return {
            "book": book,
            "active_loans": [loan for loan in loans if loan.is_borrowed],
            "reservations": [loan for loan in loans if loan.is_reservation],
            "history": [loan for loan in loans if not loan.is_borrowed and not loan.is_reservation],
        }


book_service = BookService()
