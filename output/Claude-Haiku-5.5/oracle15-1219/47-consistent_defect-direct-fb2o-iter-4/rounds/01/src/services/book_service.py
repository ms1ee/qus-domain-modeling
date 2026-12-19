"""Book information management: CRUD, multi-condition search and inventory."""
from utils.database import DatabaseError, db_manager, fetch_dicts
from utils.logger import log_operation
from utils.validators import validator

FIELD_MAP = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Provides CRUD, search and inventory operations for books."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name, bid, author = _clean(book_name), _clean(book_id), _clean(auth)
        cat, pub, pdate = _clean(category), _clean(publisher), _clean(publish_time)
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
        ]
        if pdate:
            checks.append(validator.validate_date(pdate))
        stock_text = _clean(num_storage) if num_storage is not None else "0"
        if stock_text == "":
            stock_text = "0"
        checks.append(validator.validate_quantity(stock_text))
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if fetch_dicts(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID '{bid}' already exists. Book IDs must be unique."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat or None, pub or None, pdate or None, stock, stock),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", bid, f"Book '{name}' added with stock {stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches. Conditions are ANDed."""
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
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_inventory(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        total = int(book["NumStorage"] or 0)
        available = int(book["NumCanBorrow"] or 0)
        return {
            "total": total,
            "available": available,
            "on_loan": total - available,
            "reserved": int(book["NumBookinged"] or 0),
        }

    def update_book(self, book_id, **changes):
        bid = _clean(book_id)
        for key in changes:
            if key not in FIELD_MAP:
                return False, f"Unknown field: {key}"
        try:
            with db_manager.transaction() as conn:
                rows = fetch_dicts(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                book = rows[0]
                assignments, params = [], []
                new_storage = int(book["NumStorage"] or 0)
                for key, value in changes.items():
                    if value is None:
                        continue
                    text = _clean(value)
                    if key == "book_name":
                        ok, msg = validator.validate_book_name(text)
                    elif key == "auth":
                        ok, msg = validator.validate_author(text)
                    elif key == "category":
                        ok, msg = validator.validate_category(text)
                    elif key == "publisher":
                        ok, msg = validator.validate_publisher(text)
                    elif key == "publish_time":
                        ok, msg = validator.validate_date(text)
                    else:
                        ok, msg = validator.validate_quantity(text)
                    if not ok:
                        return False, msg
                    if key == "num_storage":
                        new_storage = int(text)
                        value = new_storage
                    assignments.append(f"{FIELD_MAP[key]} = ?")
                    params.append(value if key == "num_storage" else (text or None))
                if not assignments:
                    return False, "No changes were entered."
                old_storage = int(book["NumStorage"] or 0)
                if new_storage != old_storage:
                    new_available = int(book["NumCanBorrow"] or 0) + (new_storage - old_storage)
                    if new_available < 0:
                        return False, "Stock cannot be reduced below the number of copies currently on loan."
                    if int(book["NumBookinged"] or 0) > new_storage:
                        return False, "Stock cannot be lower than the current number of reservations."
                    assignments.append("NumCanBorrow = ?")
                    params.append(new_available)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params) + (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", bid, f"Fields updated: {', '.join(changes.keys())}")
        return True, f"Book '{bid}' modified successfully. The change has been saved."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if not fetch_dicts(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, "Book not found."
                records = fetch_dicts(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,))[0]["cnt"]
                if records:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", bid, "Book deleted")
        return True, f"Book '{bid}' deleted successfully."


book_service = BookService()
