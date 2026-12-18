"""Book catalogue service: CRUD, search and inventory fields."""
from models.book import Book
from services.auth_service import current_operator
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


class _Rejected(Exception):
    """A business-rule rejection; raising it inside a transaction rolls it back."""


_UPDATABLE = {
    "book_name": ("BookName", validator.validate_book_name),
    "auth": ("Auth", validator.validate_author),
    "category": ("Category", validator.validate_category),
    "publisher": ("Publisher", validator.validate_publisher),
    "publish_time": ("PublishTime", validator.validate_optional_date),
    "num_storage": ("NumStorage", validator.validate_quantity),
}


class BookService:
    """Book management with inventory maintenance."""

    # ----- creation ----------------------------------------------------------
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        quantity = validator.parse_quantity(num_storage if num_storage not in (None, "") else 0)
        if quantity is None:
            return False, "Stock quantity must be a non-negative integer."
        title = book_name.strip()
        bid = book_id.strip()
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "A book with this ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
                "NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (
                    title,
                    bid,
                    auth.strip(),
                    (category or "").strip() or None,
                    (publisher or "").strip() or None,
                    (publish_time or "").strip() or None,
                    quantity,
                    quantity,
                ),
            )
        except DatabaseError:
            return False, "Unable to add the book right now. Please try again later."
        log_operation("book_add", current_operator(), f"book_id={bid}, title={title}, stock={quantity}")
        return True, f"Book '{title}' added successfully (ID: {bid}, stock: {quantity})."

    # ----- queries -----------------------------------------------------------
    def _query_books(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_by_id(self, book_id):
        if not book_id:
            return None
        books = self._query_books("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        return books[0] if books else None

    def get_all_books(self):
        return self._query_books("SELECT * FROM book ORDER BY BookId")

    def search_by_title(self, keyword):
        """Fuzzy match: returns all books whose title contains the keyword."""
        text = (keyword or "").strip()
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._query_books(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{escaped}%",),
        )

    def search_by_author(self, author):
        """Exact match on author name."""
        return self._query_books("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", ((author or "").strip(),))

    def search_by_category(self, category):
        """Exact match on category."""
        return self._query_books("SELECT * FROM book WHERE Category = ? ORDER BY BookName", ((category or "").strip(),))

    def search_by_publisher(self, publisher):
        """Exact match on publisher."""
        return self._query_books("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", ((publisher or "").strip(),))

    def get_low_stock_books(self, threshold=5):
        """Books whose stock quantity is below ``threshold``."""
        return self._query_books("SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (int(threshold),))

    def count_books(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
            return int(rows[0]["c"]) if rows else 0
        except DatabaseError:
            return 0

    # ----- updates -----------------------------------------------------------
    def update_book(self, book_id, **changes):
        """Update any of: book_name, auth, category, publisher, publish_time, num_storage.

        Changing the stock quantity also adjusts the available quantity by the same delta.
        Returns (success, message).
        """
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        bid = book_id.strip()
        unknown = [key for key in changes if key not in _UPDATABLE]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}."
        values = {}
        for key, value in changes.items():
            text = "" if value is None else str(value).strip()
            ok, message = _UPDATABLE[key][1](text)
            if not ok:
                return False, message
            if key == "num_storage":
                values[key] = int(text)
            else:
                values[key] = text or None
        if not values:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise _Rejected("Book not found.")
                current = rows[0]
                assignments, params = [], []
                for key, value in values.items():
                    assignments.append(f"{_UPDATABLE[key][0]} = ?")
                    params.append(value)
                if "num_storage" in values:
                    delta = values["num_storage"] - int(current["NumStorage"] or 0)
                    new_can_borrow = int(current["NumCanBorrow"] or 0) + delta
                    if new_can_borrow < 0:
                        raise _Rejected("Stock cannot be reduced below the number of copies currently on loan.")
                    assignments.append("NumCanBorrow = ?")
                    params.append(new_can_borrow)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                db_manager.tx_execute(
                    conn,
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    params + [bid],
                )
        except _Rejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Unable to update the book right now. Please try again later."
        log_operation("book_update", current_operator(), f"book_id={bid}, fields={','.join(values)}")
        return True, "Book information updated successfully."

    # ----- deletion ----------------------------------------------------------
    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = (book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_fetch(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise _Rejected("Book not found.")
                title = rows[0]["BookName"]
                count = db_manager.tx_fetch(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))[0]["c"]
                if int(count) > 0:
                    raise _Rejected("This book has circulation records and cannot be deleted.")
                db_manager.tx_execute(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except _Rejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Unable to delete the book right now. Please try again later."
        log_operation("book_delete", current_operator(), f"book_id={bid}, title={title}")
        return True, f"Book '{title}' deleted."


book_service = BookService()
