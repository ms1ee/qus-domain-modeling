"""Book inventory service: CRUD and multi-condition search."""
from services.auth_service import current_actor
from utils.database import RuleViolation, db_manager, safe_operation
from utils.logger import log_operation
from utils.validators import clean_text, validator

BOOK_FIELDS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
               "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _opt(value):
    text = clean_text(value)
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    @safe_operation()
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Duplicate book IDs are rejected. Returns (bool, str)."""
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = _opt(category)
        pub = _opt(publisher)
        pub_time = _opt(publish_time)
        stock_raw = 0 if num_storage is None or clean_text(num_storage) == "" else num_storage
        checks = (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_time),
            validator.validate_stock(stock_raw),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(clean_text(stock_raw))
        with db_manager.transaction() as conn:
            if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone():
                raise RuleViolation(f"Book ID '{bid}' already exists. Use 'Update book' to change its record.")
            conn.execute(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, pub_time, stock, stock),
            )
        log_operation("add_book", current_actor(), f"book={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copy(ies)."

    @safe_operation(mode="none")
    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_FIELDS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    @safe_operation()
    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means leave unchanged. Returns (bool, str)."""
        bid = clean_text(book_id)
        updates = {}
        if book_name is not None:
            ok, msg = validator.validate_book_name(book_name)
            if not ok:
                return False, msg
            updates["BookName"] = clean_text(book_name)
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            updates["Auth"] = clean_text(auth)
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            updates["Category"] = _opt(category)
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            updates["Publisher"] = _opt(publisher)
        if publish_time is not None:
            ok, msg = validator.validate_optional_date(publish_time)
            if not ok:
                return False, msg
            updates["PublishTime"] = _opt(publish_time)
        new_total = None
        if num_storage is not None:
            ok, msg = validator.validate_stock(num_storage)
            if not ok:
                return False, msg
            new_total = int(clean_text(num_storage))
        if not updates and new_total is None:
            return False, "No changes were specified."
        with db_manager.transaction() as conn:
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                raise RuleViolation("Book not found.")
            if new_total is not None:
                on_loan = int(book["NumStorage"]) - int(book["NumCanBorrow"])
                if new_total < on_loan:
                    raise RuleViolation(f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan.")
                if new_total < int(book["NumBookinged"]):
                    raise RuleViolation(f"Stock cannot be lower than the {book['NumBookinged']} active reservation(s).")
                updates["NumStorage"] = new_total
                updates["NumCanBorrow"] = new_total - on_loan
            set_clause = ", ".join(f"{column} = ?" for column in updates)
            conn.execute(
                f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (*updates.values(), bid),
            )
        log_operation("update_book", current_actor(), f"book={bid} fields={','.join(updates.keys())}")
        return True, f"Book {bid} updated successfully. The change is saved."

    @safe_operation()
    def delete_book(self, book_id):
        """Delete a book with no active loans or reservations. Returns (bool, str)."""
        bid = clean_text(book_id)
        with db_manager.transaction() as conn:
            book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                raise RuleViolation("Book not found.")
            on_loan = conn.execute(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ? AND BorrowState = 1",
                (bid,)).fetchone()["n"]
            if on_loan:
                raise RuleViolation(f"Cannot delete: {on_loan} copy(ies) are currently on loan.")
            queued = conn.execute(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ? AND BookingState > 0",
                (bid,)).fetchone()["n"]
            if queued:
                raise RuleViolation(f"Cannot delete: {queued} reader(s) are waiting in the reservation queue.")
            conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("delete_book", current_actor(), f"book={bid}")
        return True, f"Book '{book['BookName']}' (ID: {bid}) has been deleted."

    @safe_operation(mode="list")
    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; the other fields are exact matches."""
        conditions, params = [], []
        text = clean_text(title)
        if text:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(text)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            cleaned = clean_text(value)
            if cleaned:
                conditions.append(f"{column} = ?")
                params.append(cleaned)
        sql = f"SELECT {BOOK_FIELDS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, tuple(params))

    @safe_operation(mode="list")
    def list_books(self):
        return self.search_books()


book_service = BookService()
