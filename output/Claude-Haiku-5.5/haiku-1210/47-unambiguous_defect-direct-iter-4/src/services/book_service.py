"""Book catalogue service: CRUD, multi-condition search and stock checks."""
from config import settings
from utils.database import db_manager
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, TotalBorrows, CreateTime, UpdateTime"
)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Create, read, update, delete and search books; maintains inventory counters."""

    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_book_by_id(self, book_id):
        """Return the book record for an exact book ID, or None."""
        bid = validator.clean(book_id)
        if not bid:
            return None
        rows = self._query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return self._query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookId")

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a partial match; other fields are exact.

        Conditions are combined with AND. Returns an empty list if no condition is given.
        """
        conditions, params = [], []
        keyword = validator.clean(title)
        if keyword:
            conditions.append("LOWER(BookName) LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(keyword.lower())}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("Publisher", publisher), ("BookId", book_id)):
            text = validator.clean(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        if not conditions:
            return []
        sql = (f"SELECT {BOOK_COLUMNS} FROM book WHERE {' AND '.join(conditions)} "
               "ORDER BY BookName, BookId")
        return self._query(sql, params)

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all seven attributes. Returns (success, message)."""
        name = validator.clean(book_name)
        bid = validator.clean(book_id)
        author = validator.clean(auth)
        cat = validator.clean(category)
        pub = validator.clean(publisher)
        pub_date = validator.clean(publish_time)
        stock_text = validator.clean(num_storage) or "0"
        for ok, message in (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_date),
            validator.validate_stock(stock_text),
        ):
            if not ok:
                return False, message
        if self.get_book_by_id(bid) is not None:
            return False, (f"Book ID '{bid}' already exists. Use 'Update book' to change "
                           "its information instead.")
        stock = int(stock_text)
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, TotalBorrows) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0)",
                (name, bid, author, cat or None, pub or None, pub_date or None, stock, stock),
            )
        except DatabaseError:
            return False, "Adding the book failed due to a database error."
        log_operation("ADD_BOOK", "admin", f"Added book {bid} '{name}' stock={stock}")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update selected fields (None = unchanged, '' clears an optional field)."""
        bid = validator.clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, f"Book '{bid}' does not exist."
        updates = {}
        new_stock = None
        if book_name is not None:
            ok, message = validator.validate_book_name(book_name)
            if not ok:
                return False, message
            updates["BookName"] = validator.clean(book_name)
        if auth is not None:
            ok, message = validator.validate_author(auth)
            if not ok:
                return False, message
            updates["Auth"] = validator.clean(auth)
        if category is not None:
            ok, message = validator.validate_category(category)
            if not ok:
                return False, message
            updates["Category"] = validator.clean(category) or None
        if publisher is not None:
            ok, message = validator.validate_publisher(publisher)
            if not ok:
                return False, message
            updates["Publisher"] = validator.clean(publisher) or None
        if publish_time is not None:
            ok, message = validator.validate_optional_date(publish_time)
            if not ok:
                return False, message
            updates["PublishTime"] = validator.clean(publish_time) or None
        if num_storage is not None:
            ok, message = validator.validate_stock(num_storage)
            if not ok:
                return False, message
            new_stock = int(validator.clean(num_storage))
        if not updates and new_stock is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                if new_stock is not None:
                    row = conn.execute(
                        "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                        (bid,)).fetchone()
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_stock < on_loan:
                        raise BusinessError(
                            f"New stock ({new_stock}) cannot be lower than the copies on loan ({on_loan}).")
                    if new_stock < row["NumBookinged"]:
                        raise BusinessError(
                            f"New stock cannot be lower than the reservation count ({row['NumBookinged']}).")
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = new_stock - on_loan
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    list(updates.values()) + [bid])
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_BOOK", "admin", f"Updated book {bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book only if no copies are on loan and no reservations are pending."""
        bid = validator.clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, f"Book '{bid}' does not exist."
        try:
            with db_manager.transaction() as conn:
                on_loan = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,)).fetchone()["c"]
                if on_loan:
                    raise BusinessError("Cannot delete: copies are still on loan. Wait until all are returned.")
                queued = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (bid,)).fetchone()["c"]
                if queued:
                    raise BusinessError("Cannot delete: the book has pending reservations.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_BOOK", "admin", f"Deleted book {bid} '{book['BookName']}'")
        return True, f"Book '{book['BookName']}' ({bid}) has been deleted."

    def get_low_stock_books(self, threshold=None):
        """Books whose stock quantity is below the threshold (default 3)."""
        limit = settings.LOW_STOCK_THRESHOLD if threshold is None else threshold
        return self._query(
            "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (limit,))

    def count_books(self) -> int:
        rows = self._query("SELECT COUNT(*) AS c FROM book")
        return int(rows[0]["c"]) if rows else 0


book_service = BookService()
