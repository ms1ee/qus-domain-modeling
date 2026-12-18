"""Book catalogue service: CRUD, multi-condition search, and status queries."""
import sqlite3

from models.entities import Book
from services.auth_service import current_actor
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def get_book_by_id(self, book_id):
        key = (book_id or "").strip()
        if not key:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (key,))
        return Book.from_row(rows[0]) if rows else None

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact. Conditions are ANDed."""
        clauses, params = [], []
        if title and title.strip():
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append("%" + _escape_like(title.strip()) + "%")
        if author and author.strip():
            clauses.append("Auth = ?")
            params.append(author.strip())
        if category and category.strip():
            clauses.append("Category = ?")
            params.append(category.strip())
        if publisher and publisher.strip():
            clauses.append("Publisher = ?")
            params.append(publisher.strip())
        if book_id and book_id.strip():
            clauses.append("BookId = ?")
            params.append(book_id.strip())
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(r) for r in db_manager.execute_query(sql, params)]

    def get_all_books(self):
        return self.search_books()

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def search_by_book_id(self, book_id):
        return self.search_books(book_id=book_id)

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = (book_name or "").strip()
        bid = (book_id or "").strip()
        author = (auth or "").strip()
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock("" if num_storage is None else str(num_storage)),
        ]
        for ok, err in checks:
            if not ok:
                return False, err
        stock = int(str(num_storage).strip()) if str(num_storage or "").strip() else 0
        cat = (category or "").strip() or None
        pub = (publisher or "").strip() or None
        pub_time = (publish_time or "").strip() or None
        try:
            with db_manager.transaction() as cur:
                if cur.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone():
                    return False, f"Book ID '{bid}' already exists. Use the update function to modify it."
                cur.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pub_time, stock, stock),
                )
        except sqlite3.Error as exc:
            log_error("ADD_BOOK", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("ADD_BOOK", current_actor(), f"book={bid} title='{name}' stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = (book_id or "").strip()
        if not bid:
            return False, "Book ID cannot be empty."
        updates = {}
        if book_name is not None and book_name.strip():
            ok, err = validator.validate_book_name(book_name)
            if not ok:
                return False, err
            updates["BookName"] = book_name.strip()
        if auth is not None and auth.strip():
            ok, err = validator.validate_author(auth)
            if not ok:
                return False, err
            updates["Auth"] = auth.strip()
        if category is not None:
            ok, err = validator.validate_category(category)
            if not ok:
                return False, err
            updates["Category"] = category.strip() or None
        if publisher is not None:
            ok, err = validator.validate_publisher(publisher)
            if not ok:
                return False, err
            updates["Publisher"] = publisher.strip() or None
        if publish_time is not None:
            ok, err = validator.validate_optional_date(publish_time)
            if not ok:
                return False, err
            updates["PublishTime"] = publish_time.strip() or None
        new_total = None
        if num_storage is not None and str(num_storage).strip() != "":
            ok, err = validator.validate_stock(str(num_storage))
            if not ok:
                return False, err
            new_total = int(str(num_storage).strip())
        try:
            with db_manager.transaction() as cur:
                row = cur.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                if new_total is not None:
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_total < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if new_total < row["NumBookinged"]:
                        return False, "Stock cannot be lower than the number of pending reservations."
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_total - on_loan
                if not updates:
                    return False, "No changes were provided."
                assignments = ", ".join(f"{col} = ?" for col in updates)
                cur.execute(f"UPDATE book SET {assignments} WHERE BookId = ?",
                            list(updates.values()) + [bid])
        except sqlite3.Error as exc:
            log_error("UPDATE_BOOK", str(exc))
            return False, DB_ERROR_MESSAGE
        updated = self.get_book_by_id(bid)
        log_operation("UPDATE_BOOK", current_actor(), f"book={bid} fields={', '.join(updates)}")
        stock_text = f", stock now {updated.num_storage}" if updated else ""
        return True, f"Book '{bid}' updated successfully{stock_text}."

    def delete_book(self, book_id):
        bid = (book_id or "").strip()
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as cur:
                row = cur.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                title = row["BookName"]
                on_loan = row["NumStorage"] - row["NumCanBorrow"]
                active = cur.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (bid,)
                ).fetchone()["c"]
                if on_loan > 0 or row["NumBookinged"] > 0 or active > 0:
                    return False, "This book cannot be deleted while copies are on loan or reservations are pending."
                cur.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                cur.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("DELETE_BOOK", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("DELETE_BOOK", current_actor(), f"book={bid} title='{title}'")
        return True, f"Book '{title}' (ID: {bid}) has been deleted."

    def get_book_status(self, book_id):
        """Return detailed status: book, on-loan count, borrowers and reservation queue; None if missing."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        borrowers = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime", (book.book_id,))
        queue = db_manager.execute_query(
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState", (book.book_id,))
        return {"book": book, "on_loan": book.on_loan, "borrowers": borrowers, "queue": queue}


book_service = BookService()
