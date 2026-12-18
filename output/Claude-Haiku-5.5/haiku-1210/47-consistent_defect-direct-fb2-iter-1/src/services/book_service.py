"""Book information management: CRUD, multi-condition search and status."""
import sqlite3

from config.settings import LOW_STOCK_THRESHOLD
from services.context import current_actor
from utils.database import db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _present(value):
    return value is not None and str(value).strip() != ""


def _nullable(value):
    return str(value).strip() or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    @staticmethod
    def _check_fields(book_name, book_id, auth, category, publisher, publish_time, num_storage):
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_quantity(num_storage),
        ]
        if _present(category):
            checks.append(validator.validate_category(category))
        if _present(publisher):
            checks.append(validator.validate_publisher(publisher))
        if _present(publish_time):
            checks.append(validator.validate_date(publish_time))
        for ok, message in checks:
            if not ok:
                return False, message
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        if num_storage is None or str(num_storage).strip() == "":
            num_storage = 0
        ok, message = self._check_fields(book_name, book_id, auth, category,
                                         publisher, publish_time, num_storage)
        if not ok:
            return False, message

        name = str(book_name).strip()
        bid = str(book_id).strip()
        author = str(auth).strip()
        cat = _nullable(category) if _present(category) else None
        pub = _nullable(publisher) if _present(publisher) else None
        pub_time = _nullable(publish_time) if _present(publish_time) else None
        quantity = int(str(num_storage).strip())
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is not None:
                    return False, f"A book with ID {bid} already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pub_time, quantity, quantity))
        except sqlite3.Error as exc:
            log_error("add book", f"{bid}: {exc}")
            return False, DB_ERROR_MESSAGE

        log_operation("add book", current_actor(), f"added book {bid} '{name}' stock={quantity}")
        return True, f"Book '{name}' (ID: {bid}) added with {quantity} copies."

    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Every supplied condition must match."""
        clauses, params = [], []
        if _present(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(str(title).strip())}%")
        if _present(author):
            clauses.append("Auth = ?")
            params.append(str(author).strip())
        if _present(category):
            clauses.append("Category = ?")
            params.append(str(category).strip())
        if _present(book_id):
            clauses.append("BookId = ?")
            params.append(str(book_id).strip())
        if _present(publisher):
            clauses.append("Publisher = ?")
            params.append(str(publisher).strip())
        if not clauses:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(clauses) + " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_book_id(self, book_id):
        return self.search_books(book_id=book_id)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a field; an empty string clears optional fields."""
        bid = str(book_id or "").strip()
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if _present(category):
            checks.append(validator.validate_category(category))
        if _present(publisher):
            checks.append(validator.validate_publisher(publisher))
        if _present(publish_time):
            checks.append(validator.validate_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_quantity(num_storage))
        for ok, message in checks:
            if not ok:
                return False, message

        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    return False, f"Book {bid} not found."
                sets, params = [], []
                if book_name is not None:
                    sets.append("BookName = ?")
                    params.append(book_name.strip())
                if auth is not None:
                    sets.append("Auth = ?")
                    params.append(auth.strip())
                if category is not None:
                    sets.append("Category = ?")
                    params.append(_nullable(category))
                if publisher is not None:
                    sets.append("Publisher = ?")
                    params.append(_nullable(publisher))
                if publish_time is not None:
                    sets.append("PublishTime = ?")
                    params.append(_nullable(publish_time))
                if num_storage is not None:
                    new_total = int(str(num_storage).strip())
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_total < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                    if new_total < row["NumBookinged"]:
                        return False, f"Stock cannot be lower than the {row['NumBookinged']} active reservations."
                    sets.append("NumStorage = ?")
                    params.append(new_total)
                    sets.append("NumCanBorrow = ?")
                    params.append(new_total - on_loan)
                if not sets:
                    return False, "No changes were provided."
                sets.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", params + [bid])
        except sqlite3.Error as exc:
            log_error("update book", f"{bid}: {exc}")
            return False, DB_ERROR_MESSAGE

        log_operation("update book", current_actor(), f"updated book {bid}")
        return True, f"Book {bid} has been modified successfully."

    def delete_book(self, book_id):
        bid = str(book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                    return False, f"Book {bid} not found."
                records = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,))["cnt"]
                if records:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("delete book", f"{bid}: {exc}")
            return False, DB_ERROR_MESSAGE

        log_operation("delete book", current_actor(), f"deleted book {bid}")
        return True, f"Book {bid} has been deleted."

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    def get_book_status(self, book_id):
        """Return book details with current loans and the reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId", (bid,))
        queue = db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState", (bid,))
        total = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,))
        return {
            "book": book,
            "loans": loans,
            "reservations": queue,
            "total_loans": total[0]["cnt"] if total else 0,
        }


book_service = BookService()
