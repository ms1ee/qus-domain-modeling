"""Book information management: CRUD, multi-condition search, inventory and status queries."""
from typing import Optional

from models.entities import Book, CirculationRecord
from services.service_errors import BusinessRuleError
from utils.database import db_manager, DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator, first_error


def _clean(value) -> Optional[str]:
    return None if value is None else str(value).strip()


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _scalar(conn, sql, params=()):
    return conn.execute(sql, tuple(params)).fetchone()[0]


class BookService:
    """Operations on the book table. Permission checks are performed by the menus."""

    def __init__(self, db=None):
        self._db = db or db_manager

    def book_exists(self, book_id) -> bool:
        return self.get_book_by_id(book_id) is not None

    def get_book_by_id(self, book_id) -> Optional[Book]:
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = self._db.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list:
        try:
            rows = self._db.execute_query("SELECT * FROM book ORDER BY BookName")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list:
        """Multi-condition search. Title is a partial match; other fields are exact matches.
        Conditions are combined with AND. No conditions returns all books."""
        conditions, params = [], []
        keyword = _clean(title)
        if keyword:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(keyword)}%")
        for column, value in (("Auth", author), ("Category", category), ("BookId", book_id), ("Publisher", publisher)):
            cleaned = _clean(value)
            if cleaned:
                conditions.append(f"{column} = ?")
                params.append(cleaned)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName"
        try:
            rows = self._db.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all seven information items. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        pt = _clean(publish_time) or None
        stock_text = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)
        error = first_error(
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pt),
            validator.validate_non_negative_int(stock_text),
        )
        if error:
            return False, error
        stock = int(stock_text)
        try:
            with self._db.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone():
                    raise BusinessRuleError(f"Book ID '{bid}' already exists.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pt, stock, stock),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("add_book", str(exc))
            return False, "Adding the book failed because of a database error."
        log_operation("ADD_BOOK", None, f"book={bid} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with stock {stock}."

    def update_book(self, book_id, book_name=None, author=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a field; an empty optional value clears it.
        Changing the stock keeps the available quantity and reservations consistent."""
        bid = _clean(book_id)
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_title(book_name))
        if author is not None:
            checks.append(validator.validate_author(author))
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_optional_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
        error = first_error(*checks)
        if error:
            return False, error
        try:
            with self._db.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                updates, params = [], []

                def add(column, value):
                    updates.append(f"{column} = ?")
                    params.append(value)

                if book_name is not None:
                    add("BookName", _clean(book_name))
                if author is not None:
                    add("Auth", _clean(author))
                if category is not None:
                    add("Category", _clean(category) or None)
                if publisher is not None:
                    add("Publisher", _clean(publisher) or None)
                if publish_time is not None:
                    add("PublishTime", _clean(publish_time) or None)
                if num_storage is not None:
                    new_stock = int(_clean(num_storage))
                    on_loan = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
                    if row["NumBookinged"] > new_stock + on_loan:
                        raise BusinessRuleError(
                            f"Stock cannot be set to {new_stock}: the book has {row['NumBookinged']} reservation(s)."
                        )
                    delta = new_stock - row["NumStorage"]
                    new_available = max(0, min(row["NumCanBorrow"] + delta, new_stock))
                    add("NumStorage", new_stock)
                    add("NumCanBorrow", new_available)
                if not updates:
                    raise BusinessRuleError("No changes were provided.")
                updates.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(updates)} WHERE BookId = ?", tuple(params + [bid]))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("update_book", str(exc))
            return False, "Update failed because of a database error."
        log_operation("UPDATE_BOOK", None, f"book={bid}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no active loans or reservations. The menu asks for confirmation first."""
        bid = _clean(book_id)
        try:
            with self._db.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise BusinessRuleError("Book not found.")
                on_loan = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
                if on_loan:
                    raise BusinessRuleError(f"Cannot delete: {on_loan} copy(ies) are currently on loan.")
                reserved = _scalar(
                    conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0", (bid,)
                )
                if reserved:
                    raise BusinessRuleError("Cannot delete: the book has active reservations.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_BOOK", None, f"book={bid}")
        return True, f"Book {bid} has been deleted."

    def get_book_status(self, book_id):
        """Detailed book information plus its loans and reservation queue. Returns None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = self._db.execute_query(
                "SELECT u.*, b.BookName AS BookName FROM user_book u JOIN book b ON b.BookId = u.BookId "
                "WHERE u.BookId = ? AND (u.BorrowState = 1 OR u.BookingState > 0) ORDER BY u.BookingState, u.rowid",
                (book.bookId,),
            )
        except DatabaseError:
            return None
        records = [CirculationRecord.from_row(row) for row in rows]
        return {
            "book": book,
            "active_loans": [r for r in records if r.borrowState],
            "reservations": [r for r in records if not r.borrowState and r.bookingState > 0],
        }


book_service = BookService()
