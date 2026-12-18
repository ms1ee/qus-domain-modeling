"""Book catalogue management: CRUD, search, inventory counters, and status queries."""

from services.auth_service import auth_service
from utils.database import DB_ERRORS, BusinessRuleError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


def compact_reservation_queue(conn, book_id: str) -> None:
    """Renumber the reservation queue of a book as 1..n, preserving order."""
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState, RecordId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
            (position, row["RecordId"]),
        )


class BookService:
    """Business operations on the book table."""

    ALLOWED_UPDATES = {
        "book_name": "BookName",
        "auth": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
        "num_storage": "NumStorage",
    }

    @staticmethod
    def _safe_query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DB_ERRORS:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0) -> tuple:
        """Add a book with all seven parameters. Returns (success, message)."""
        name = clean_text(book_name) or ""
        bid = clean_text(book_id) or ""
        author = clean_text(auth) or ""
        category = clean_text(category)
        publisher = clean_text(publisher)
        publish_time = clean_text(publish_time)

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category or ""),
            validator.validate_publisher(publisher or ""),
            validator.validate_optional_date(publish_time or ""),
            validator.validate_quantity(0 if num_storage is None else num_storage),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(str(0 if num_storage is None else num_storage).strip())

        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists. Use the update function to change its details."
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, category, publisher, publish_time, stock, stock),
                )
        except DB_ERRORS as exc:
            log_error("add_book", str(exc))
            return False, "Failed to add the book due to a database error."
        log_operation("add_book", auth_service.actor_id(), f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the book record for an exact book ID, or None."""
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = self._safe_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def list_books(self) -> list:
        return self._safe_query("SELECT * FROM book ORDER BY BookName, BookId")

    def update_book(self, book_id, **changes) -> tuple:
        """Update any of: book_name, auth, category, publisher, publish_time, num_storage.
        Values of None are left unchanged. Returns (success, message)."""
        bid = clean_text(book_id) or ""
        if self.get_book_by_id(bid) is None:
            return False, "Book ID not found."
        updates = {}
        for key, value in changes.items():
            if key not in self.ALLOWED_UPDATES:
                return False, f"Unknown field '{key}'."
            if value is None:
                continue
            if key == "book_name":
                ok, error = validator.validate_book_name(value)
                new = clean_text(value)
            elif key == "auth":
                ok, error = validator.validate_author(value)
                new = clean_text(value)
            elif key == "category":
                ok, error = validator.validate_category(value)
                new = clean_text(value)
            elif key == "publisher":
                ok, error = validator.validate_publisher(value)
                new = clean_text(value)
            elif key == "publish_time":
                ok, error = validator.validate_optional_date(value)
                new = clean_text(value)
            else:
                ok, error = validator.validate_quantity(value)
                new = int(str(value).strip()) if ok else None
            if not ok:
                return False, error
            updates[key] = new
        if not updates:
            return False, "No changes were provided."

        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if row is None:
                    raise BusinessRuleError("Book ID not found.")
                assignments = [f"{self.ALLOWED_UPDATES[k]} = ?" for k in updates]
                params = list(updates.values())
                if "num_storage" in updates:
                    new_stock = updates["num_storage"]
                    active = conn.execute(
                        "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ? AND BorrowState = 1",
                        (bid,),
                    ).fetchone()["n"]
                    if new_stock < active:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {active} copies currently on loan."
                        )
                    if new_stock < row["NumBookinged"]:
                        raise BusinessRuleError(
                            "Stock cannot be lower than the current number of reservations."
                        )
                    assignments.append("NumCanBorrow = ?")
                    params.append(new_stock - active)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    (*params, bid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        log_operation("update_book", auth_service.actor_id(),
                      f"book_id={bid} fields={', '.join(updates)}")
        return True, f"Book {bid} updated successfully (fields: {', '.join(updates)})."

    def delete_book(self, book_id) -> tuple:
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = clean_text(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise BusinessRuleError("Book ID not found.")
                count = conn.execute(
                    "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["n"]
                if count > 0:
                    raise BusinessRuleError(
                        "This book has circulation records and cannot be deleted."
                    )
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_book", auth_service.actor_id(), f"book_id={bid}")
        return True, f"Book {bid} deleted successfully."

    @staticmethod
    def _like(keyword: str) -> str:
        escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return f"%{escaped}%"

    def _search(self, sql, value):
        ok, error = validator.validate_search_keyword(value)
        if not ok:
            return []
        return self._safe_query(sql, (clean_text(value),))

    def search_by_title(self, keyword) -> list:
        """Fuzzy title search: all books whose title contains the keyword."""
        ok, _ = validator.validate_search_keyword(keyword)
        if not ok:
            return []
        return self._safe_query(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (self._like(clean_text(keyword)),),
        )

    def search_by_author(self, author) -> list:
        """Exact author match."""
        return self._search("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", author)

    def search_by_category(self, category) -> list:
        """All books in the given category."""
        return self._search("SELECT * FROM book WHERE Category = ? ORDER BY BookName", category)

    def search_by_book_id(self, book_id) -> list:
        """Exact book ID match (returns at most one record)."""
        return self._search("SELECT * FROM book WHERE BookId = ?", book_id)

    def search_by_publisher(self, publisher) -> list:
        """All books from the given publisher."""
        return self._search("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", publisher)

    def get_book_status(self, book_id):
        """Book details plus active loans and reservation queue. None when not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = self._safe_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        queue = self._safe_query(
            "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name, ub.BorrowTime AS Requested "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        return {"book": book, "loans": loans, "reservations": queue}


book_service = BookService()
