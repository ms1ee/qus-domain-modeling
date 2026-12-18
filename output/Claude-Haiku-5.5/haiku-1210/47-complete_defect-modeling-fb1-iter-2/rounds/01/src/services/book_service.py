"""Book catalogue and inventory service."""
from models.book import Book
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, FRIENDLY_DB_ERROR, db_manager
from utils.logger import log_operation
from utils.validators import validator
from config.settings import LOW_STOCK_THRESHOLD

UPDATABLE_FIELDS = {
    "book_name": ("BookName", validator.validate_book_name),
    "author": ("Auth", validator.validate_author),
    "category": ("Category", validator.validate_category),
    "publisher": ("Publisher", validator.validate_publisher),
    "publish_time": ("PublishTime", validator.validate_optional_date),
    "num_storage": ("NumStorage", validator.validate_quantity),
}
OPTIONAL_TEXT_FIELDS = ("category", "publisher", "publish_time")


def _norm(value):
    return "" if value is None else str(value).strip()


def _opt(value):
    text = _norm(value)
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business logic for book records and inventory."""

    def get_book_by_id(self, book_id):
        bid = _norm(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def count_books(self):
        return db_manager.scalar("SELECT COUNT(*) AS c FROM book")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_quantity(num_storage),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        bid = _norm(book_id)
        stock = int(_norm(num_storage))
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "A book with this ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (_norm(book_name), bid, _norm(auth), _opt(category), _opt(publisher),
                 _opt(publish_time), stock, stock),
            )
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("ADD_BOOK", auth_service.actor_id(), f"book={bid} stock={stock}")
        return True, f"Book '{_norm(book_name)}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, **changes):
        bid = _norm(book_id)
        if not changes:
            return False, "No changes were provided."
        current = self.get_book_by_id(bid)
        if current is None:
            return False, "Book not found."
        sets, params = [], []
        new_storage = None
        for key, value in changes.items():
            if key not in UPDATABLE_FIELDS:
                return False, f"Unknown field: {key}"
            column, check = UPDATABLE_FIELDS[key]
            ok, msg = check(value)
            if not ok:
                return False, msg
            if key == "num_storage":
                new_storage = int(_norm(value))
                continue
            sets.append(f"{column} = ?")
            params.append(_opt(value) if key in OPTIONAL_TEXT_FIELDS else _norm(value))
        if new_storage is not None:
            on_loan = current.numStorage - current.numCanBorrow
            new_available = new_storage - on_loan
            if new_available < 0:
                return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
            if current.numBookinged > new_storage:
                return False, f"Stock cannot be lower than the {current.numBookinged} pending reservations."
            sets.extend(["NumStorage = ?", "NumCanBorrow = ?"])
            params.extend([new_storage, new_available])
        if not sets:
            return False, "No changes were provided."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(bid)
        try:
            db_manager.execute_update(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", tuple(params))
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("UPDATE_BOOK", auth_service.actor_id(), f"book={bid} fields={list(changes)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        bid = _norm(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                if active > 0:
                    raise BusinessRuleError(f"Cannot delete: {active} copies are currently on loan.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("DELETE_BOOK", auth_service.actor_id(), f"book={bid}")
        return True, f"Book '{book.bookName}' (ID: {bid}) deleted successfully."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        clauses, params = [], []
        if _norm(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_norm(title))}%")
        if _norm(author):
            clauses.append("Auth = ?")
            params.append(_norm(author))
        if _norm(category):
            clauses.append("Category = ?")
            params.append(_norm(category))
        if _norm(book_id):
            clauses.append("BookId = ?")
            params.append(_norm(book_id))
        if _norm(publisher):
            clauses.append("Publisher = ?")
            params.append(_norm(publisher))
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,)
            )
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]


book_service = BookService()
