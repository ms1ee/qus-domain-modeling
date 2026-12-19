"""Book management service: CRUD, search and inventory maintenance."""

from typing import List, Optional, Tuple

from models.book import Book
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}
OPTIONAL_FIELDS = ("category", "publisher", "publish_time")


def _clean_optional(value) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def cancel_reservation_tx(conn, student_id, book_id) -> bool:
    """Remove a student's reservation inside an open transaction and shift the queue.

    Returns True when a reservation was removed, False when there was none.
    """
    row = conn.execute(
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    ).fetchone()
    if row is None or not row["BookingState"] or int(row["BookingState"]) <= 0:
        return False
    position = int(row["BookingState"])
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )
    return True


class BookService:
    """Business logic for books."""

    @staticmethod
    def _validate_book_fields(book_name, book_id, auth, category, publisher, publish_time) -> Tuple[bool, str]:
        ok, msg = validator.validate_book_name(book_name)
        if not ok:
            return ok, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return ok, msg
        ok, msg = validator.validate_author(auth)
        if not ok:
            return ok, msg
        ok, msg = validator.validate_category(category)
        if not ok:
            return ok, msg
        ok, msg = validator.validate_publisher(publisher)
        if not ok:
            return ok, msg
        return validator.validate_optional_date(publish_time)

    @staticmethod
    def _validate_update_value(key, value) -> Tuple[bool, str]:
        if key == "book_name":
            return validator.validate_book_name(value)
        if key == "auth":
            return validator.validate_author(value)
        if key == "category":
            return validator.validate_category(value)
        if key == "publisher":
            return validator.validate_publisher(value)
        if key == "publish_time":
            return validator.validate_optional_date(value)
        if key == "num_storage":
            return validator.validate_non_negative_int(value, "Stock quantity")
        return False, f"Field '{key}' cannot be updated."

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0) -> Tuple[bool, str]:
        """Add a new book. Duplicate book IDs are rejected."""
        ok, msg = self._validate_book_fields(book_name, book_id, auth, category, publisher, publish_time)
        if not ok:
            return False, msg
        ok, msg = validator.validate_non_negative_int(num_storage, "Stock quantity")
        if not ok:
            return False, msg
        bid = str(book_id).strip()
        title = str(book_name).strip()
        stock = int(str(num_storage).strip())
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is not None:
                    return False, f"Book ID '{bid}' already exists. Duplicate books are rejected."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (title, bid, str(auth).strip(), _clean_optional(category),
                     _clean_optional(publisher), _clean_optional(publish_time), stock, stock),
                )
        except DatabaseError:
            return False, "Could not add the book because of a database error."
        log_operation("BOOK_ADD", None, f"book_id={bid}, stock={stock}")
        return True, f"Book '{title}' (ID {bid}) was added successfully with {stock} copies."

    def _query_books(self, sql, params=()) -> List[Book]:
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_by_id(self, book_id) -> Optional[Book]:
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return None
        books = self._query_books("SELECT * FROM book WHERE BookId = ?", (bid,))
        return books[0] if books else None

    def get_all_books(self) -> List[Book]:
        return self._query_books("SELECT * FROM book ORDER BY BookId")

    def search_by_title(self, keyword) -> List[Book]:
        """Fuzzy match: returns every book whose title contains the keyword."""
        kw = "" if keyword is None else str(keyword).strip()
        if not kw:
            return []
        escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._query_books(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{escaped}%",),
        )

    def search_by_author(self, author) -> List[Book]:
        """Exact match on the author name."""
        return self._query_books("SELECT * FROM book WHERE Auth = ? ORDER BY BookName",
                                 (str(author or "").strip(),))

    def search_by_category(self, category) -> List[Book]:
        """Filter by category."""
        return self._query_books("SELECT * FROM book WHERE Category = ? ORDER BY BookName",
                                 (str(category or "").strip(),))

    def search_by_publisher(self, publisher) -> List[Book]:
        """Return all books from the publisher."""
        return self._query_books("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName",
                                 (str(publisher or "").strip(),))

    def update_book(self, book_id, **fields) -> Tuple[bool, str]:
        """Update book fields. Changing the stock keeps the available quantity consistent."""
        bid = "" if book_id is None else str(book_id).strip()
        if not fields:
            return False, "No changes were provided."
        for key, value in fields.items():
            if key not in UPDATABLE_FIELDS:
                return False, f"Field '{key}' cannot be updated."
            ok, msg = self._validate_update_value(key, value)
            if not ok:
                return False, msg

        assignments, params = [], []
        new_stock = None
        for key, value in fields.items():
            if key == "num_storage":
                new_stock = int(str(value).strip())
                continue
            assignments.append(f"{UPDATABLE_FIELDS[key]} = ?")
            if key in OPTIONAL_FIELDS:
                params.append(_clean_optional(value))
            else:
                params.append(str(value).strip())

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?",
                                   (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                if new_stock is not None:
                    old_stock = int(row["NumStorage"] or 0)
                    available = int(row["NumCanBorrow"] or 0)
                    new_available = max(0, min(new_stock, available + (new_stock - old_stock)))
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_stock, new_available]
                sql = ("UPDATE book SET " + ", ".join(assignments)
                       + ", UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?")
                params.append(bid)
                conn.execute(sql, params)
        except DatabaseError:
            return False, "Could not update the book because of a database error."
        log_operation("BOOK_UPDATE", None, f"book_id={bid}, fields={sorted(fields)}")
        return True, "Book information was modified successfully."

    def delete_book(self, book_id) -> Tuple[bool, str]:
        """Delete a book. Books on loan or with reservations cannot be deleted."""
        bid = "" if book_id is None else str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookId, NumBookinged FROM book WHERE BookId = ?",
                                   (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                active = int(conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,)).fetchone()["c"])
                if active > 0:
                    return False, f"Cannot delete: {active} copy(ies) are currently on loan."
                if int(row["NumBookinged"] or 0) > 0:
                    return False, "Cannot delete: the book has reservations in its queue."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            log_error("BOOK_DELETE", f"failed for {bid}")
            return False, "Could not delete the book because of a database error."
        log_operation("BOOK_DELETE", None, f"book_id={bid}")
        return True, f"Book (ID {bid}) was deleted successfully."


book_service = BookService()
