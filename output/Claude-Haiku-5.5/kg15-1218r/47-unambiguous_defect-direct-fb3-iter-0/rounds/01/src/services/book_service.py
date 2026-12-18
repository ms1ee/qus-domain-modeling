"""Book service: CRUD, multi-condition search, status queries and inventory bookkeeping."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator
from services.auth_service import auth_service

UPDATABLE_FIELDS = {
    "book_name": ("BookName", validator.validate_book_name),
    "auth": ("Auth", validator.validate_author),
    "category": ("Category", validator.validate_category),
    "publisher": ("Publisher", validator.validate_publisher),
    "publish_time": ("PublishTime", validator.validate_optional_date),
    "num_storage": ("NumStorage", validator.validate_stock),
}
OPTIONAL_FIELDS = ("category", "publisher", "publish_time")


def _text(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _text(value)
    return text or None


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class BookService:
    """Manages book records and inventory counters.

    NumStorage: total copies. NumCanBorrow: copies currently available for loan.
    NumBookinged: number of active reservations (never more than NumStorage)."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a new book. Returns (success, message)."""
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        category = _optional(category)
        publisher = _optional(publisher)
        publish_time = _optional(publish_time)
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(num_storage),
        ]
        for valid, error in checks:
            if not valid:
                return False, error
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use 'Update book' to modify it."
        stock = int(_text(num_storage))
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, category, publisher, publish_time, stock, stock))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", _operator(), f"book_id={bid}")
        return True, f"Book '{name}' ({bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the book record or None."""
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_text(book_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def update_book(self, book_id, **changes):
        """Update one or more fields of a book. Returns (success, message)."""
        bid = _text(book_id)
        if not changes:
            return False, "No changes were provided."
        assignments = {}
        for key, value in changes.items():
            if key not in UPDATABLE_FIELDS:
                return False, f"Field '{key}' cannot be updated."
            _, validate = UPDATABLE_FIELDS[key]
            if key == "num_storage":
                valid, error = validate(value)
                converted = int(_text(value)) if valid else None
            else:
                converted = _optional(value) if key in OPTIONAL_FIELDS else _text(value)
                valid, error = validate(converted)
            if not valid:
                return False, error
            assignments[key] = converted
        try:
            with db_manager.transaction() as conn:
                book = db_manager.tx_fetchone(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError("Book not found.")
                sets, params = [], []
                for key, value in assignments.items():
                    if key == "num_storage":
                        loaned = book["NumStorage"] - book["NumCanBorrow"]
                        if value < loaned:
                            raise BusinessRuleError(
                                f"Stock cannot be lower than the {loaned} copies currently on loan.")
                        if value < book["NumBookinged"]:
                            raise BusinessRuleError(
                                f"Stock cannot be lower than the {book['NumBookinged']} active reservations.")
                        sets += ["NumStorage = ?", "NumCanBorrow = ?"]
                        params += [value, value - loaned]
                    else:
                        sets.append(f"{UPDATABLE_FIELDS[key][0]} = ?")
                        params.append(value)
                sets.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                db_manager.tx_exec(conn, f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", tuple(params))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", _operator(), f"book_id={bid} fields={list(assignments)}")
        return True, "Book information updated successfully. The database has been modified."

    def delete_book(self, book_id):
        """Delete a book that has no active loans or reservations. Returns (success, message)."""
        bid = _text(book_id)
        try:
            with db_manager.transaction() as conn:
                book = db_manager.tx_fetchone(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError("Book not found.")
                busy = db_manager.tx_fetchone(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                          "AND (BorrowState = 1 OR BookingState > 0)", (bid,))
                if busy["cnt"] > 0:
                    raise BusinessRuleError("Cannot delete: the book has active loans or reservations.")
                db_manager.tx_exec(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.tx_exec(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", _operator(), f"book_id={bid}")
        return True, f"Book '{book['BookName']}' ({bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search (conditions are combined with AND).

        title: fuzzy, case-insensitive partial match. Other fields: exact match."""
        conditions, params = [], []
        if _text(title):
            conditions.append("instr(LOWER(BookName), LOWER(?)) > 0")
            params.append(_text(title))
        if _text(author):
            conditions.append("Auth = ?")
            params.append(_text(author))
        if _text(category):
            conditions.append("Category = ?")
            params.append(_text(category))
        if _text(publisher):
            conditions.append("Publisher = ?")
            params.append(_text(publisher))
        if _text(book_id):
            conditions.append("BookId = ?")
            params.append(_text(book_id))
        if not conditions:
            return []
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookId"
        try:
            return db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookId",
                (threshold,))
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Detailed book information with current loans and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = _text(book_id)
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime", (bid,))
            queue = db_manager.execute_query(
                "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState", (bid,))
        except DatabaseError:
            loans, queue = [], []
        return {"book": book, "loans": loans, "queue": queue}


book_service = BookService()
