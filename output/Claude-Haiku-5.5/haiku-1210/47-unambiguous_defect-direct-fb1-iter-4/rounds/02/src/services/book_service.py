"""Book catalogue management: CRUD, multi-condition search, status and inventory."""

from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager, fetch_all
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")
DB_FAILURE_MESSAGE = "The operation failed because of a database error. Please try again later."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Operations on the ``book`` table and its inventory counters.

    Inventory model:
      NumStorage   - copies in stock on the shelf (decreases on borrow, increases on return)
      NumCanBorrow - copies free for loan (kept in step with NumStorage)
      NumBookinged - users waiting in the reservation queue
    """

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category) or None
        publisher = _clean(publisher) or None
        publish_time = _clean(publish_time) or None
        stock_text = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_non_negative_int(stock_text, "Stock quantity"),
        ]
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
        for valid, message in checks:
            if not valid:
                return False, message
        stock = validator.to_int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if fetch_all(conn, "SELECT 1 FROM book WHERE BookId = ?", (book_id,)):
                    raise BusinessRuleError(f"Book ID '{book_id}' already exists. Use update to change it.")
                conn.execute(
                    """INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime,
                                         NumStorage, NumCanBorrow, NumBookinged)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                    (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        log_operation("add_book", auth_service.operator_id(), f"book {book_id} added ({stock} copies)")
        return True, f"Book '{book_name}' (ID: {book_id}) was added with {stock} copies."

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (_clean(book_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self) -> list:
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName")
        except DatabaseError:
            return []

    def count_books(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS total FROM book")[0]["total"]
        except DatabaseError:
            return 0

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list:
        """Multi-condition search. Blank criteria are ignored; conditions are ANDed.

        - title: fuzzy (partial, case-insensitive) match
        - author, category, publisher: exact match (case-insensitive)
        - book_id: exact match
        """
        clauses, params = [], []
        title = _clean(title)
        if title:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title)}%")
        for column, value in (("Auth", author), ("Category", category), ("Publisher", publisher)):
            value = _clean(value)
            if value:
                clauses.append(f"{column} = ? COLLATE NOCASE")
                params.append(value)
        book_id = _clean(book_id)
        if book_id:
            clauses.append("BookId = ?")
            params.append(book_id)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        try:
            return db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book{where} ORDER BY BookName", params)
        except DatabaseError:
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps the existing value."""
        book_id = _clean(book_id)
        changes = {}
        if book_name is not None:
            book_name = _clean(book_name)
            valid, message = validator.validate_book_name(book_name)
            if not valid:
                return False, message
            changes["BookName"] = book_name
        if auth is not None:
            auth = _clean(auth)
            valid, message = validator.validate_author(auth)
            if not valid:
                return False, message
            changes["Auth"] = auth
        if category is not None:
            category = _clean(category)
            valid, message = validator.validate_category(category)
            if not valid:
                return False, message
            changes["Category"] = category or None
        if publisher is not None:
            publisher = _clean(publisher)
            valid, message = validator.validate_publisher(publisher)
            if not valid:
                return False, message
            changes["Publisher"] = publisher or None
        if publish_time is not None:
            publish_time = _clean(publish_time)
            if publish_time:
                valid, message = validator.validate_date(publish_time)
                if not valid:
                    return False, message
            changes["PublishTime"] = publish_time or None
        new_stock = None
        if num_storage is not None:
            stock_text = _clean(num_storage)
            valid, message = validator.validate_non_negative_int(stock_text, "Stock quantity")
            if not valid:
                return False, message
            new_stock = validator.to_int(stock_text)
        if not changes and new_stock is None:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn, f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    raise BusinessRuleError("Book not found.")
                book = rows[0]
                if new_stock is not None:
                    old_stock = int(book["NumStorage"] or 0)
                    reserved = int(book["NumBookinged"] or 0)
                    available = int(book["NumCanBorrow"] or 0)
                    if new_stock < reserved:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the number of reservations ({reserved}).")
                    delta = new_stock - old_stock
                    new_available = available + delta
                    if new_available < 0:
                        raise BusinessRuleError(
                            f"Cannot reduce stock: only {available} copies are currently on the shelf.")
                    changes["NumStorage"] = new_stock
                    changes["NumCanBorrow"] = new_available
                assignments = ", ".join(f"{column} = ?" for column in changes)
                conn.execute(f"UPDATE book SET {assignments} WHERE BookId = ?",
                             (*changes.values(), book_id))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        log_operation("update_book", auth_service.operator_id(), f"book {book_id} updated")
        return True, f"Book {book_id} updated successfully ({len(changes)} field(s) changed)."

    def delete_book(self, book_id):
        """Delete a book that has no active loans and no reservations."""
        book_id = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT 1 FROM book WHERE BookId = ?", (book_id,)):
                    raise BusinessRuleError("Book not found.")
                loans = fetch_all(conn,
                                  "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 1",
                                  (book_id,))[0]["total"]
                if loans:
                    raise BusinessRuleError(f"Cannot delete: {loans} copy(ies) are currently on loan.")
                queued = fetch_all(conn,
                                   "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BookingState > 0",
                                   (book_id,))[0]["total"]
                if queued:
                    raise BusinessRuleError(f"Cannot delete: {queued} user(s) are waiting in the reservation queue.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (book_id,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        log_operation("delete_book", auth_service.operator_id(), f"book {book_id} deleted")
        return True, f"Book {book_id} was deleted."

    def get_book_status(self, book_id):
        """Return book details with its active loans and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                """SELECT u.StudentId, us.Name, u.BorrowTime
                   FROM user_book u JOIN user us ON us.StudentId = u.StudentId
                   WHERE u.BookId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime""",
                (book["BookId"],))
            queue = db_manager.execute_query(
                """SELECT u.StudentId, us.Name, u.BookingState AS QueuePosition
                   FROM user_book u JOIN user us ON us.StudentId = u.StudentId
                   WHERE u.BookId = ? AND u.BookingState > 0 ORDER BY u.BookingState""",
                (book["BookId"],))
        except DatabaseError:
            loans, queue = [], []
        status = dict(book)
        status["active_loans"] = loans
        status["reservations"] = queue
        return status


book_service = BookService()
