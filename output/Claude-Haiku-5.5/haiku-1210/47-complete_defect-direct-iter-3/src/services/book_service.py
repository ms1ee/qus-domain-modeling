"""Book catalogue management: CRUD operations, search and inventory information."""
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.circulation_helpers import active_loans_for_book
from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)


def _clean(value):
    return "" if value is None else str(value).strip()


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business operations on the book table with inventory maintenance."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        when = _clean(publish_time)
        for check in (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(when),
        ):
            if not check[0]:
                return False, check[1]
        stock = validator.parse_non_negative_int(0 if num_storage in (None, "") else num_storage)
        if stock is None:
            return False, "Stock quantity must be a non-negative whole number."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is not None:
                    raise TransactionAbort(f"Book ID {bid} already exists.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat or None, pub or None, when or None, stock, stock),
                )
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", auth_service.actor_id(), f"book={bid} title={name}")
        return True, f"Book '{name}' ({bid}) added with {stock} copies in stock."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = _clean(book_id)
        updates = {}
        if book_name is not None:
            ok, message = validator.validate_book_title(book_name)
            if not ok:
                return False, message
            updates["BookName"] = _clean(book_name)
        if auth is not None:
            ok, message = validator.validate_author(auth)
            if not ok:
                return False, message
            updates["Auth"] = _clean(auth)
        if category is not None:
            ok, message = validator.validate_category(category)
            if not ok:
                return False, message
            updates["Category"] = _clean(category) or None
        if publisher is not None:
            ok, message = validator.validate_publisher(publisher)
            if not ok:
                return False, message
            updates["Publisher"] = _clean(publisher) or None
        if publish_time is not None:
            ok, message = validator.validate_optional_date(publish_time)
            if not ok:
                return False, message
            updates["PublishTime"] = _clean(publish_time) or None
        new_stock = None
        if num_storage is not None:
            new_stock = validator.parse_non_negative_int(num_storage)
            if new_stock is None:
                return False, "Stock quantity must be a non-negative whole number."
        if not updates and new_stock is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise TransactionAbort("Book not found.")
                if new_stock is not None:
                    delta = new_stock - int(book["NumStorage"] or 0)
                    new_available = int(book["NumCanBorrow"] or 0) + delta
                    if new_available < 0:
                        raise TransactionAbort("Stock cannot be reduced below the copies currently on loan.")
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = new_available
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(updates.values()) + (bid,),
                )
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", auth_service.actor_id(), f"book={bid}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise TransactionAbort("Book not found.")
                if active_loans_for_book(conn, bid) > 0:
                    raise TransactionAbort("This book has active loans and cannot be deleted yet.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", auth_service.actor_id(), f"book={bid}")
        return True, f"Book {bid} and its circulation records were deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search: title is fuzzy; author, category, book ID and publisher are exact."""
        conditions, params = [], []
        title_text = _clean(title)
        if title_text:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(title_text)}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))
        if not conditions:
            return []
        sql = f"SELECT {BOOK_COLUMNS} FROM book WHERE {' AND '.join(conditions)} ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def get_book_count(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")[0]["cnt"])
        except DatabaseError:
            return 0

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []


book_service = BookService()
