"""Book catalogue service: CRUD, multi-condition search, inventory and status queries."""
from __future__ import annotations

from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from utils.database import db_manager, fetch_one, DB_ERRORS, DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator, clean_text

_UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _check_field(key, text):
    if key == "book_name":
        return validator.validate_text(text, 30, True)
    if key == "auth":
        return validator.validate_text(text, 20, True)
    if key == "category":
        return validator.validate_text(text, 10, False)
    if key == "publisher":
        return validator.validate_text(text, 30, False)
    if key == "publish_time":
        return validator.validate_date(text) if text else (True, "")
    if key == "num_storage":
        return validator.validate_non_negative_int(text)
    return False, f"Unknown field '{key}'."


def _like_escape(text: str) -> str:
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


class BookService:
    # ----- create -----
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 parameters. Returns (success, message)."""
        book_name = clean_text(book_name)
        book_id = clean_text(book_id)
        auth = clean_text(auth)
        category = clean_text(category) or None
        publisher = clean_text(publisher) or None
        publish_time = clean_text(publish_time) or None
        stock_text = clean_text(num_storage) or "0"

        checks = [
            _check_field("book_name", book_name),
            validator.validate_book_id(book_id),
            _check_field("auth", auth),
            _check_field("category", category or ""),
            _check_field("publisher", publisher or ""),
            _check_field("publish_time", publish_time or ""),
            _check_field("num_storage", stock_text),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)):
                    return False, "A book with this ID already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
                )
        except DB_ERRORS as exc:
            log_error("add_book", f"{book_id}: {exc}")
            return False, "Could not add the book because of a database error."
        log_operation("add_book", "admin", f"book {book_id}")
        return True, f"Book '{book_name}' ({book_id}) added successfully with {stock} copies."

    # ----- read -----
    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean_text(book_id),))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list:
        return [Book.from_row(r) for r in db_manager.execute_query("SELECT * FROM book ORDER BY BookId")]

    def search(self, title=None, author=None, category=None, publisher=None) -> list:
        """Multi-condition search. Title is fuzzy; the other conditions are exact."""
        clauses, params = [], []
        title = clean_text(title)
        if title:
            clauses.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{_like_escape(title)}%")
        if clean_text(author):
            clauses.append("Auth = ?")
            params.append(clean_text(author))
        if clean_text(category):
            clauses.append("Category = ?")
            params.append(clean_text(category))
        if clean_text(publisher):
            clauses.append("Publisher = ?")
            params.append(clean_text(publisher))
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName"
        return [Book.from_row(r) for r in db_manager.execute_query(sql, params)]

    def search_by_title(self, keyword) -> list:
        return self.search(title=keyword)

    def search_by_author(self, author) -> list:
        return self.search(author=author)

    def search_by_category(self, category) -> list:
        return self.search(category=category)

    def search_by_publisher(self, publisher) -> list:
        return self.search(publisher=publisher)

    def search_by_book_id(self, book_id):
        return self.get_book_by_id(book_id)

    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD) -> list:
        rows = db_manager.execute_query(
            "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,)
        )
        return [Book.from_row(r) for r in rows]

    def get_book_status(self, book_id):
        """Return book details with current borrowers and reservation queue, or None."""
        book_id = clean_text(book_id)
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        borrowers = db_manager.execute_query(
            "SELECT ub.StudentId AS StudentId, u.Name AS Name, ub.BorrowTime AS BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book_id,),
        )
        queue = db_manager.execute_query(
            "SELECT ub.StudentId AS StudentId, u.Name AS Name, ub.BookingState AS BookingState "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book_id,),
        )
        return {"book": book, "borrowers": borrowers, "reservations": queue}

    # ----- update -----
    def update_book(self, book_id, **fields):
        """Update any of: book_name, auth, category, publisher, publish_time, num_storage."""
        book_id = clean_text(book_id)
        converted = {}
        for key, value in fields.items():
            if key not in _UPDATABLE_COLUMNS:
                return False, f"Unknown field '{key}'."
            text = clean_text(value)
            ok, error = _check_field(key, text)
            if not ok:
                return False, error
            if key == "num_storage":
                converted[key] = int(text)
            elif key in ("category", "publisher", "publish_time"):
                converted[key] = text or None
            else:
                converted[key] = text
        if not converted:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if row is None:
                    return False, "Book not found."
                assignments, params = [], []
                for key, value in converted.items():
                    assignments.append(f"{_UPDATABLE_COLUMNS[key]} = ?")
                    params.append(value)
                if "num_storage" in converted:
                    delta = converted["num_storage"] - int(row["NumStorage"] or 0)
                    new_available = int(row["NumCanBorrow"] or 0) + delta
                    if new_available < 0:
                        return False, "Stock cannot be reduced below the number of copies currently on loan."
                    assignments.append("NumCanBorrow = ?")
                    params.append(new_available)
                params.append(book_id)
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        except DB_ERRORS as exc:
            log_error("update_book", f"{book_id}: {exc}")
            return False, "Update failed because of a database error."
        log_operation("update_book", "admin", f"book {book_id}: {sorted(converted)}")
        return True, "Book information updated successfully."

    # ----- delete -----
    def delete_book(self, book_id):
        """Delete a book and its circulation history. Confirmation is handled by the menu."""
        book_id = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)) is None:
                    return False, "Book not found."
                loans = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                                  (book_id,))
                if int(loans["cnt"]) > 0:
                    return False, "This book is currently on loan and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (book_id,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except (DatabaseError, *DB_ERRORS[1:]) as exc:
            log_error("delete_book", f"{book_id}: {exc}")
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", "admin", f"deleted book {book_id}")
        return True, f"Book {book_id} and its circulation records were deleted."


book_service = BookService()
