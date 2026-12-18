"""Book catalogue management service."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from services.auth_service import auth_service
from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_all, guarded
from utils.logger import log_operation
from utils.validators import validator

_UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}
_UPDATE_VALIDATORS = {
    "book_name": validator.validate_book_name,
    "auth": validator.validate_author,
    "category": validator.validate_category,
    "publisher": validator.validate_publisher,
    "publish_time": validator.validate_optional_date,
    "num_storage": validator.validate_non_negative_int,
}


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """CRUD, search and inventory operations on books."""

    @guarded(lambda: None)
    def get_book_by_id(self, book_id):
        key = _clean(book_id)
        if key is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (key,))
        return Book.from_row(rows[0]) if rows else None

    @guarded(lambda: [])
    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _clean(book_name) or ""
        key = _clean(book_id) or ""
        author = _clean(auth) or ""
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        stock_text = "0" if num_storage in (None, "") else str(num_storage).strip()
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(key),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(stock_text),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(stock_text)
        if self.get_book_by_id(key) is not None:
            return False, f"Book ID '{key}' already exists."
        db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, key, author, category, publisher, publish_time, stock, stock),
        )
        log_operation("add_book", auth_service.actor(), f"Added book {key} ({name}) with stock {stock}")
        return True, f"Book '{name}' added successfully (ID: {key}, stock: {stock})."

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def update_book(self, book_id, **fields):
        key = _clean(book_id)
        if key is None:
            return False, "Book ID cannot be empty."
        if not fields:
            return False, "No changes were provided."
        for name in fields:
            if name not in _UPDATABLE_COLUMNS:
                return False, f"Field '{name}' cannot be updated."
        with db_manager.transaction() as conn:
            rows = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (key,))
            if not rows:
                return False, "Book not found."
            row = rows[0]
            assignments, params = [], []
            for name, value in fields.items():
                ok, error = _UPDATE_VALIDATORS[name](value)
                if not ok:
                    return False, error
                if name == "num_storage":
                    new_total = int(str(value).strip())
                    on_loan = fetch_all(
                        conn,
                        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                        (key,),
                    )[0]["c"]
                    if new_total < on_loan:
                        return False, f"Total copies cannot be lower than the {on_loan} copy(ies) on loan."
                    if new_total < row["NumBookinged"]:
                        return False, (f"Total copies cannot be lower than the {row['NumBookinged']} "
                                       "pending reservation(s).")
                    shelf_stock = new_total - on_loan
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [shelf_stock, shelf_stock]
                else:
                    assignments.append(f"{_UPDATABLE_COLUMNS[name]} = ?")
                    params.append(_clean(value))
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                         tuple(params) + (key,))
        log_operation("update_book", auth_service.actor(), f"Updated fields {sorted(fields)} of book {key}")
        return True, "Book information updated successfully."

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def delete_book(self, book_id):
        key = _clean(book_id)
        if key is None:
            return False, "Book ID cannot be empty."
        with db_manager.transaction() as conn:
            rows = fetch_all(conn, "SELECT BookName FROM book WHERE BookId = ?", (key,))
            if not rows:
                return False, "Book not found."
            active = fetch_all(
                conn,
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (key,),
            )[0]["c"]
            if active:
                return False, "Cannot delete: the book has active loans or pending reservations."
            conn.execute("DELETE FROM user_book WHERE BookId = ?", (key,))
            conn.execute("DELETE FROM book WHERE BookId = ?", (key,))
        log_operation("delete_book", auth_service.actor(), f"Deleted book {key}")
        return True, f"Book '{rows[0]['BookName']}' (ID: {key}) has been deleted."

    @guarded(lambda: [])
    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        clauses, params = [], []
        if _clean(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_clean(title))}%")
        if _clean(author):
            clauses.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            clauses.append("Category = ?")
            params.append(_clean(category))
        if _clean(publisher):
            clauses.append("Publisher = ?")
            params.append(_clean(publisher))
        if _clean(book_id):
            clauses.append("BookId = ?")
            params.append(_clean(book_id))
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookId"
        return db_manager.execute_query(sql, params)

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    @guarded(lambda: [])
    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookId",
            (threshold,),
        )


book_service = BookService()
