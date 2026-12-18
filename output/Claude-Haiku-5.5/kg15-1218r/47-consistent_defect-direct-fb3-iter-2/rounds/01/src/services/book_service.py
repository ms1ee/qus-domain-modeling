"""Book catalogue service: CRUD operations, inventory maintenance and multi-condition search."""

from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import get_current_actor, log_operation
from utils.validators import (
    validate_author,
    validate_book_id,
    validate_book_title,
    validate_category,
    validate_optional_date,
    validate_publisher,
    validate_stock,
)

_UPDATABLE = {
    "book_name": ("BookName", validate_book_title, False),
    "auth": ("Auth", validate_author, False),
    "category": ("Category", validate_category, True),
    "publisher": ("Publisher", validate_publisher, True),
    "publish_time": ("PublishTime", validate_optional_date, True),
}


def _clean(value):
    if value is None:
        return ""
    return str(value).strip()


def _clean_optional(value):
    return _clean(value) or None


def _stock_value(value):
    text = _clean(value)
    return int(text) if text else 0


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Manages book records and their inventory counters."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book. Returns (success, message)."""
        checks = [
            validate_book_title(book_name),
            validate_book_id(book_id),
            validate_author(auth),
            validate_category(category),
            validate_publisher(publisher),
            validate_optional_date(publish_time),
            validate_stock(num_storage),
        ]
        for valid, error in checks:
            if not valid:
                return False, error
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean_optional(category)
        pub = _clean_optional(publisher)
        pub_time = _clean_optional(publish_time)
        stock = _stock_value(num_storage)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone():
                    raise BusinessRuleError(f"Book ID '{bid}' already exists.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pub_time, stock, stock),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Failed to add the book due to a database error."
        log_operation("ADD_BOOK", get_current_actor(), f"Book {bid} '{name}' added with {stock} copies")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        return rows[0] if rows else None

    def update_book(self, book_id, **changes):
        """Update book fields. Keyword names: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = _clean(book_id)
        updates = {}
        for key, raw in changes.items():
            if key == "num_storage":
                valid, error = validate_stock(raw)
                if not valid:
                    return False, error
                updates["num_storage"] = _stock_value(raw)
            elif key in _UPDATABLE:
                column, validator, optional = _UPDATABLE[key]
                valid, error = validator(raw)
                if not valid:
                    return False, error
                updates[column] = _clean_optional(raw) if optional else _clean(raw)
            else:
                return False, f"Unknown field: {key}"
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                if "num_storage" in updates:
                    new_total = updates.pop("num_storage")
                    loaned = row["NumStorage"] - row["NumCanBorrow"]
                    if new_total < loaned:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {loaned} copy(ies) currently on loan."
                        )
                    if new_total < row["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {row['NumBookinged']} queued reservation(s)."
                        )
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_total - loaned
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), bid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_BOOK", get_current_actor(), f"Book {bid} updated: {', '.join(updates)}")
        return True, f"Book {bid} modified successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise BusinessRuleError("Book not found.")
                count = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["total"]
                if count:
                    raise BusinessRuleError(
                        f"Book cannot be deleted: it has {count} circulation record(s)."
                    )
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_BOOK", get_current_actor(), f"Book {bid} deleted")
        return True, f"Book {bid} has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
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
        return db_manager.execute_query(sql, params)

    def get_all_books(self):
        return self.search_books()


book_service = BookService()
