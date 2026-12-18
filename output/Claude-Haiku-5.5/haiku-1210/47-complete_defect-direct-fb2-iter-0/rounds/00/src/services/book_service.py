"""Book information management service (CRUD and multi-condition search)."""
from services.auth_service import current_operator_id
from utils.database import db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _clean(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Adds, updates, deletes and searches books."""

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact. Returns a list of books."""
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
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, tuple(params))

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 data items. Returns (bool, str)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        pubtime = _clean(publish_time)
        stock_text = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)

        ok, error = validator.validate_book_title(name)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        ok, error = validator.validate_author(author)
        if not ok:
            return False, error
        if cat:
            ok, error = validator.validate_category(cat)
            if not ok:
                return False, error
        if pub:
            ok, error = validator.validate_publisher(pub)
            if not ok:
                return False, error
        if pubtime:
            ok, error = validator.validate_date(pubtime)
            if not ok:
                return False, error
        ok, error = validator.validate_non_negative_int(stock_text, "Stock quantity")
        if not ok:
            return False, error
        stock = int(stock_text)
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat or None, pub or None, pubtime or None, stock, stock),
        )
        if not ok:
            return False, "Failed to add the book due to a database error."
        log_operation("BOOK_ADD", current_operator_id(), f"book={bid} title={name}")
        return True, f"Book added successfully: '{name}' (ID: {bid}), stock quantity {stock}."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None = unchanged; empty string clears an optional field. Returns (bool, str)."""
        bid = _clean(book_id)
        existing = self.get_book_by_id(bid)
        if existing is None:
            return False, "Book not found."
        assignments, params = [], []
        if book_name is not None:
            ok, error = validator.validate_book_title(book_name)
            if not ok:
                return False, error
            assignments.append("BookName = ?")
            params.append(_clean(book_name))
        if auth is not None:
            ok, error = validator.validate_author(auth)
            if not ok:
                return False, error
            assignments.append("Auth = ?")
            params.append(_clean(auth))
        if category is not None:
            value = _clean(category)
            if value:
                ok, error = validator.validate_category(value)
                if not ok:
                    return False, error
            assignments.append("Category = ?")
            params.append(value or None)
        if publisher is not None:
            value = _clean(publisher)
            if value:
                ok, error = validator.validate_publisher(value)
                if not ok:
                    return False, error
            assignments.append("Publisher = ?")
            params.append(value or None)
        if publish_time is not None:
            value = _clean(publish_time)
            if value:
                ok, error = validator.validate_date(value)
                if not ok:
                    return False, error
            assignments.append("PublishTime = ?")
            params.append(value or None)
        if num_storage is not None:
            ok, error = validator.validate_non_negative_int(num_storage, "Stock quantity")
            if not ok:
                return False, error
            new_storage = int(_clean(num_storage))
            old_storage = int(existing["NumStorage"] or 0)
            old_can = int(existing["NumCanBorrow"] or 0)
            on_loan = old_storage - old_can
            new_can = old_can + (new_storage - old_storage)
            if new_can < 0:
                return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
            if new_storage < int(existing["NumBookinged"] or 0):
                return False, "Stock cannot be lower than the number of current reservations."
            assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
            params.extend([new_storage, new_can])
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(bid)
        ok = db_manager.execute_update(
            f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params)
        )
        if not ok:
            return False, "Update failed due to a database error."
        log_operation("BOOK_UPDATE", current_operator_id(), f"book={bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, str)."""
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        records = db_manager.fetch_scalar("SELECT COUNT(*) FROM user_book WHERE BookId = ?", (bid,))
        if records is None:
            return False, "Deletion failed due to a database error."
        if records > 0:
            return False, "This book has circulation records (loans, returns or reservations) and cannot be deleted."
        ok = db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        if not ok:
            return False, "Deletion failed due to a database error."
        log_operation("BOOK_DELETE", current_operator_id(), f"book={bid}")
        return True, f"Book '{bid}' deleted."


book_service = BookService()
