"""Book information management: CRUD, search and inventory fields."""
from services.auth_service import auth_service
from utils.database import db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}

SEARCH_CONDITIONS = {
    "title": "BookName LIKE ? ORDER BY BookName",
    "author": "Auth = ? ORDER BY BookName",
    "category": "Category = ? ORDER BY BookName",
    "book_id": "BookId = ?",
    "publisher": "Publisher = ? ORDER BY BookName",
}


def _text(value):
    return "" if value is None else str(value).strip()


def _normalize_optional(value):
    text = _text(value)
    return text or None


def _to_int(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return int(_text(value))


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (bool success, str message)."""
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        category = _normalize_optional(category)
        publisher = _normalize_optional(publisher)
        publish_time = _normalize_optional(publish_time)
        stock_raw = 0 if num_storage is None or _text(num_storage) == "" else num_storage

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_stock(stock_raw),
        ]
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
        for ok, error in checks:
            if not ok:
                return False, error
        stock = _to_int(stock_raw)
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID '{bid}' already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, category, publisher, publish_time, stock, stock),
                )
            log_operation("ADD_BOOK", auth_service.actor_id(), f"Added book {bid} '{name}'")
            return True, f"Book '{name}' ({bid}) added successfully."
        except Exception as exc:
            log_error("ADD_BOOK", str(exc))
            return False, "Adding the book failed because of a database error."

    def get_book_by_id(self, book_id):
        """Return the book record as a dict, or None."""
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_text(book_id),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def update_book(self, book_id, **fields):
        """Update book fields: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = _text(book_id)
        if not fields:
            return False, "No fields to update."
        unknown = [key for key in fields if key not in FIELD_COLUMNS]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}"
        normalized = {}
        for key, value in fields.items():
            if key == "num_storage":
                ok, error = validator.validate_stock(value)
                if not ok:
                    return False, error
                normalized[key] = _to_int(value)
            elif key in ("category", "publisher", "publish_time"):
                value = _normalize_optional(value)
                if value is not None:
                    check = {
                        "category": validator.validate_category,
                        "publisher": validator.validate_publisher,
                        "publish_time": validator.validate_date,
                    }[key]
                    ok, error = check(value)
                    if not ok:
                        return False, error
                normalized[key] = value
            else:
                check = validator.validate_book_name if key == "book_name" else validator.validate_author
                ok, error = check(value)
                if not ok:
                    return False, error
                normalized[key] = _text(value)
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    return False, "Book not found."
                set_parts, params = [], []
                for key, value in normalized.items():
                    set_parts.append(f"{FIELD_COLUMNS[key]} = ?")
                    params.append(value)
                if "num_storage" in normalized:
                    new_total = normalized["num_storage"]
                    old_total = int(row["NumStorage"] or 0)
                    available = int(row["NumCanBorrow"] or 0)
                    new_available = max(0, min(available + (new_total - old_total), new_total))
                    set_parts.append("NumCanBorrow = ?")
                    params.append(new_available)
                set_parts.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(
                    f"UPDATE book SET {', '.join(set_parts)} WHERE BookId = ?",
                    (*params, bid),
                )
            log_operation("UPDATE_BOOK", auth_service.actor_id(), f"Updated book {bid}: {sorted(fields)}")
            return True, "Book information updated successfully."
        except Exception as exc:
            log_error("UPDATE_BOOK", str(exc))
            return False, "Update failed because of a database error."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, str)."""
        bid = _text(book_id)
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    return False, "Book not found."
                records = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,))["cnt"]
                if records:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
            log_operation("DELETE_BOOK", auth_service.actor_id(), f"Deleted book {bid}")
            return True, f"Book '{row['BookName']}' ({bid}) has been deleted."
        except Exception as exc:
            log_error("DELETE_BOOK", str(exc))
            return False, "Deletion failed because of a database error."

    def search_books(self, by, keyword):
        """Search books. by: title (fuzzy), author, category, book_id, publisher (exact)."""
        text = _text(keyword)
        condition = SEARCH_CONDITIONS.get(_text(by).lower())
        if not text or condition is None:
            return []
        params = (f"%{text}%",) if _text(by).lower() == "title" else (text,)
        return db_manager.execute_query(f"SELECT * FROM book WHERE {condition}", params)

    def get_book_status(self, book_id):
        """Return {'book', 'borrowers', 'reservations'} for a book, or None if it does not exist."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        borrowers = db_manager.execute_query(
            "SELECT u.StudentId, usr.Name, u.BorrowTime FROM user_book u "
            "JOIN user usr ON usr.StudentId = u.StudentId "
            "WHERE u.BookId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT u.StudentId, usr.Name, u.BookingState AS QueuePosition FROM user_book u "
            "JOIN user usr ON usr.StudentId = u.StudentId "
            "WHERE u.BookId = ? AND u.BookingState > 0 ORDER BY u.BookingState",
            (bid,),
        )
        return {"book": book, "borrowers": borrowers, "reservations": reservations}


book_service = BookService()
