"""Book information management service."""
from services.common import optional, renumber_queue, run_transaction, text  # noqa: F401
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

UPDATABLE_COLUMNS = ("BookName", "Auth", "Category", "Publisher", "PublishTime", "NumStorage")


def _check_field(column, value):
    """Validate one updatable field. Returns (ok, message, normalized_value)."""
    if column == "BookName":
        ok, msg = validator.validate_book_title(value)
        return ok, msg, text(value)
    if column == "Auth":
        ok, msg = validator.validate_author(value)
        return ok, msg, text(value)
    if column == "Category":
        ok, msg = validator.validate_category(value)
        return ok, msg, optional(value)
    if column == "Publisher":
        ok, msg = validator.validate_publisher(value)
        return ok, msg, optional(value)
    if column == "PublishTime":
        if optional(value) is None:
            return True, "", None
        ok, msg = validator.validate_date(value)
        return ok, msg, text(value)
    ok, msg = validator.validate_non_negative_int(value)
    return ok, msg, int(text(value)) if ok else None


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book. Duplicate book IDs are rejected. Returns (bool success, str message)."""
        ok, msg = validator.validate_book_title(book_name)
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
        if optional(publish_time) is not None:
            ok, msg = validator.validate_date(publish_time)
            if not ok:
                return False, msg
        ok, msg = validator.validate_non_negative_int("0" if num_storage in (None, "") else str(num_storage))
        if not ok:
            return False, msg
        stock = int("0" if num_storage in (None, "") else str(num_storage).strip())
        bid = text(book_id)
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use the update function to modify it."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    text(book_name),
                    bid,
                    text(auth),
                    optional(category),
                    optional(publisher),
                    optional(publish_time),
                    stock,
                    stock,
                ),
            )
        except DatabaseError:
            return False, "Failed to add the book due to a database error."
        log_operation("add_book", "admin", f"book={bid}")
        return True, f"Book '{text(book_name)}' added (ID: {bid}, stock: {stock})."

    def get_book_by_id(self, book_id):
        bid = text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def update_book(self, book_id, updates):
        """Update fields given as a dict {column: value}. Returns (bool success, str message)."""
        bid = text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        if not isinstance(updates, dict) or not updates:
            return False, "No changes were specified."
        assignments, params = [], []
        for column, value in updates.items():
            if column not in UPDATABLE_COLUMNS:
                return False, f"Field '{column}' cannot be updated."
            ok, msg, normalized = _check_field(column, value)
            if not ok:
                return False, msg
            assignments.append(f"{column} = ?")
            params.append(normalized)
            if column == "NumStorage":
                assignments.append("NumCanBorrow = ?")
                params.append(normalized)
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(bid)
        try:
            db_manager.execute_update(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params))
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update_book", "admin", f"book={bid} fields={list(updates)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book with no active loans or reservations. Returns (bool success, str message)."""
        bid = text(book_id)

        def _delete(conn, bid):
            book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                return False, "Book not found."
            active = conn.execute(
                "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (bid,),
            ).fetchone()[0]
            if active:
                return False, "The book has active loans or reservations and cannot be deleted."
            conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
            return True, f"Book '{book['BookName']}' (ID: {bid}) deleted."

        ok, msg = run_transaction("delete_book", _delete, bid)
        if ok:
            log_operation("delete_book", "admin", f"book={bid}")
        return ok, msg

    def _search(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def search_by_title(self, keyword):
        """Fuzzy title search (partial match)."""
        kw = text(keyword).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._search(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName", (f"%{kw}%",)
        )

    def search_by_author(self, author):
        return self._search("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (text(author),))

    def search_by_category(self, category):
        return self._search("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (text(category),))

    def search_by_id(self, book_id):
        return self._search("SELECT * FROM book WHERE BookId = ?", (text(book_id),))

    def search_by_publisher(self, publisher):
        return self._search("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (text(publisher),))

    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = self._search(
            "SELECT ur.StudentId, u.Name, ur.BorrowTime FROM user_book ur "
            "JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime",
            (bid,),
        )
        queue = self._search(
            "SELECT ur.BookingState AS QueuePosition, ur.StudentId, u.Name FROM user_book ur "
            "JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 ORDER BY ur.BookingState",
            (bid,),
        )
        return {"book": book, "loans": loans, "reservations": queue}


book_service = BookService()
