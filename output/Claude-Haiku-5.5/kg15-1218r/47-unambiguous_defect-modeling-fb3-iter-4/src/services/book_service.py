"""Book management service: CRUD, multi-condition search and inventory rules."""
from models.entities import Book
from services import inventory
from services.auth_service import auth_service
from utils.database import GENERIC_DB_ERROR, db_manager, db_safe
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def __init__(self):
        self.db = db_manager

    @db_safe((False, GENERIC_DB_ERROR))
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all seven attributes. Duplicate book IDs are rejected."""
        ok, msg = validator.validate_book_title(book_name)
        if not ok:
            return False, msg
        bid = _clean(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_author(auth)
        if not ok:
            return False, msg
        category_value = _clean(category) or None
        if category_value is not None:
            ok, msg = validator.validate_category(category_value)
            if not ok:
                return False, msg
        publisher_value = _clean(publisher) or None
        if publisher_value is not None:
            ok, msg = validator.validate_publisher(publisher_value)
            if not ok:
                return False, msg
        publish_value = _clean(publish_time) or None
        if publish_value is not None:
            ok, msg = validator.validate_date(publish_value)
            if not ok:
                return False, msg
        stock_raw = "0" if num_storage in (None, "") else str(num_storage)
        ok, msg = validator.validate_non_negative_int(stock_raw)
        if not ok:
            return False, msg
        stock = int(stock_raw.strip())
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use the update function to change its information."
        title = _clean(book_name)
        self.db.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (title, bid, _clean(auth), category_value, publisher_value, publish_value, stock, stock),
        )
        log_operation("BOOK_ADD", auth_service.operator_id(), f"book_id={bid} stock={stock}")
        return True, f"Book '{title}' ({bid}) added successfully with {stock} copies."

    @db_safe(None)
    def get_book_by_id(self, book_id):
        rows = self.db.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        return Book.from_row(rows[0]) if rows else None

    @db_safe(None)
    def get_all_books(self):
        rows = self.db.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    @db_safe(None)
    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search; all supplied conditions must match.

        title: fuzzy (partial match); author, category, book_id, publisher: exact match.
        """
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_clean(title))}%")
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
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        rows = self.db.execute_query(sql, tuple(params))
        return [Book.from_row(row) for row in rows]

    @db_safe((False, GENERIC_DB_ERROR))
    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        """Update selected attributes. None means unchanged; empty category/publisher/publish_time clears them."""
        bid = _clean(book_id)
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if row is None:
                return False, f"Book '{bid}' was not found."
            updates = {}
            if book_name is not None:
                ok, msg = validator.validate_book_title(book_name)
                if not ok:
                    return False, msg
                updates["BookName"] = _clean(book_name)
            if auth is not None:
                ok, msg = validator.validate_author(auth)
                if not ok:
                    return False, msg
                updates["Auth"] = _clean(auth)
            if category is not None:
                ok, msg = validator.validate_category(category)
                if not ok:
                    return False, msg
                updates["Category"] = _clean(category) or None
            if publisher is not None:
                ok, msg = validator.validate_publisher(publisher)
                if not ok:
                    return False, msg
                updates["Publisher"] = _clean(publisher) or None
            if publish_time is not None:
                if _clean(publish_time):
                    ok, msg = validator.validate_date(publish_time)
                    if not ok:
                        return False, msg
                updates["PublishTime"] = _clean(publish_time) or None
            if num_storage is not None:
                ok, msg = validator.validate_non_negative_int(str(num_storage))
                if not ok:
                    return False, msg
                stock = int(str(num_storage).strip())
                loans = inventory.count_active_loans(conn, bid)
                if stock < loans:
                    return False, f"Stock cannot be lower than the {loans} copy(ies) currently on loan."
                updates["NumStorage"] = stock
            if not updates:
                return False, "No changes were provided."
            assignments = [f"{column} = ?" for column in updates]
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            conn.execute(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                tuple(list(updates.values()) + [bid]),
            )
            inventory.sync_book_counters(conn, bid)
            updated = conn.execute(
                "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
            ).fetchone()
        log_operation("BOOK_UPDATE", auth_service.operator_id(), f"book_id={bid}")
        return True, (
            f"Book '{bid}' modified successfully. Stock: {updated['NumStorage']}, "
            f"available: {updated['NumCanBorrow']}, reserved: {updated['NumBookinged']}."
        )

    @db_safe((False, GENERIC_DB_ERROR))
    def delete_book(self, book_id):
        """Delete a book. Books with active loans or reservations cannot be deleted."""
        bid = _clean(book_id)
        with self.db.transaction() as conn:
            row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            if row is None:
                return False, f"Book '{bid}' was not found."
            loans = inventory.count_active_loans(conn, bid)
            if loans > 0:
                return False, f"Cannot delete: {loans} copy(ies) are currently on loan."
            reservations = inventory.count_reservations(conn, bid)
            if reservations > 0:
                return False, f"Cannot delete: {reservations} user(s) are waiting in the reservation queue."
            conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("BOOK_DELETE", auth_service.operator_id(), f"book_id={bid}")
        return True, f"Book '{row['BookName']}' ({bid}) deleted successfully."


book_service = BookService()
