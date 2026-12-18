"""Book catalogue service: CRUD, multi-condition search and inventory bookkeeping."""
import sqlite3

from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged"
)


def _norm(value):
    return "" if value is None else str(value).strip()


def _opt(value):
    text = _norm(value)
    return text or None


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def get_book_by_id(self, book_id):
        bid = _norm(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _norm(book_name)
        bid = _norm(book_id)
        author = _norm(auth)
        cat = _opt(category)
        pub = _opt(publisher)
        ptime = _opt(publish_time)
        stock_text = _norm(num_storage) or "0"
        for ok, msg in (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_publish_time(ptime),
            validator.validate_stock(stock_text),
        ):
            if not ok:
                return False, msg
        stock = int(stock_text)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, stock, stock),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_ADD", auth_service.actor_id(), f"added book {bid} '{name}' stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update the given fields. None keeps a field; an empty string clears an optional field."""
        bid = _norm(book_id)
        updates = {}
        if book_name is not None:
            ok, msg = validator.validate_book_name(book_name)
            if not ok:
                return False, msg
            updates["BookName"] = _norm(book_name)
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            updates["Auth"] = _norm(auth)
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
            ok, msg = validator.validate_publish_time(publish_time)
            if not ok:
                return False, msg
            updates["PublishTime"] = _opt(publish_time)
        new_stock = None
        if num_storage is not None:
            ok, msg = validator.validate_stock(num_storage)
            if not ok:
                return False, msg
            new_stock = int(_norm(num_storage))
        if not updates and new_stock is None:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                if new_stock is not None:
                    old_storage = row["NumStorage"]
                    new_available = row["NumCanBorrow"] + (new_stock - old_storage)
                    if new_available < 0:
                        on_loan = old_storage - row["NumCanBorrow"]
                        raise BusinessError(f"Stock cannot be reduced to {new_stock}: {on_loan} copy(ies) are on loan.")
                    if row["NumBookinged"] > new_stock:
                        raise BusinessError("Stock cannot be lower than the current reservation count.")
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = new_available
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), bid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("BOOK_UPDATE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_UPDATE", auth_service.actor_id(), f"updated book {bid}: {sorted(updates)}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Confirmation is handled by the menu."""
        bid = _norm(book_id)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise BusinessError("Book not found.")
                records = conn.execute("SELECT COUNT(*) FROM user_book WHERE BookId = ?", (bid,)).fetchone()[0]
                if records:
                    raise BusinessError("Cannot delete: this book has circulation records (loans or reservations).")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("BOOK_DELETE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_DELETE", auth_service.actor_id(), f"deleted book {bid}")
        return True, f"Book {bid} deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (AND). Title is a fuzzy match; other fields are exact matches."""
        conditions, params = [], []
        keyword = _opt(title)
        if keyword:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(keyword)}%")
        for column, value in (("Auth", author), ("Category", category), ("BookId", book_id),
                              ("Publisher", publisher)):
            text = _opt(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []


book_service = BookService()
