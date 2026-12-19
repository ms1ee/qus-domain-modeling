"""Book catalogue service: CRUD, multi-condition search and inventory fields."""
import sqlite3

from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from services.common import BusinessError, clean, current_operator, remove_from_queue
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def get_book_by_id(self, book_id):
        bid = clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return self._query_books([], [])

    def _query_books(self, clauses, params):
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(r) for r in db_manager.execute_query(sql, tuple(params))]

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def search_by_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches (AND)."""
        clauses, params = [], []
        if clean(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(clean(title))}%")
        if clean(author):
            clauses.append("Auth = ?")
            params.append(clean(author))
        if clean(category):
            clauses.append("Category = ?")
            params.append(clean(category))
        if clean(publisher):
            clauses.append("Publisher = ?")
            params.append(clean(publisher))
        if clean(book_id):
            clauses.append("BookId = ?")
            params.append(clean(book_id))
        return self._query_books(clauses, params)

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        rows = db_manager.execute_query(
            "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,)
        )
        return [Book.from_row(r) for r in rows]

    def _validate(self, book_name, book_id, auth, category, publisher, publish_time, stock):
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(stock),
        ]
        for ok, msg in checks:
            if not ok:
                return msg
        return None

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = clean(book_name)
        bid = clean(book_id)
        writer = clean(auth)
        cat = clean(category) or None
        pub = clean(publisher) or None
        pub_time = clean(publish_time) or None
        stock_text = clean(num_storage) or "0"
        error = self._validate(name, bid, writer, cat, pub, pub_time, stock_text)
        if error:
            return False, error
        if self.get_book_by_id(bid) is not None:
            return False, "A book with this ID already exists."
        stock = int(stock_text)
        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, writer, cat, pub, pub_time, stock, stock),
        )
        if not ok:
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_ADD", current_operator(), f"book_id={bid} stock={stock}")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def update_book(self, book_id, **changes):
        """Update book fields. Allowed keys: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        assignments, params = [], []
        for key, value in changes.items():
            if key == "book_name":
                ok, msg = validator.validate_book_title(value)
                if not ok:
                    return False, msg
                assignments.append("BookName = ?")
                params.append(clean(value))
            elif key == "auth":
                ok, msg = validator.validate_author(value)
                if not ok:
                    return False, msg
                assignments.append("Auth = ?")
                params.append(clean(value))
            elif key in ("category", "publisher"):
                check = validator.validate_category if key == "category" else validator.validate_publisher
                ok, msg = check(value)
                if not ok:
                    return False, msg
                assignments.append(f"{'Category' if key == 'category' else 'Publisher'} = ?")
                params.append(clean(value) or None)
            elif key == "publish_time":
                ok, msg = validator.validate_optional_date(value)
                if not ok:
                    return False, msg
                assignments.append("PublishTime = ?")
                params.append(clean(value) or None)
            elif key == "num_storage":
                ok, msg = validator.validate_stock(value)
                if not ok:
                    return False, msg
                stock = int(clean(value))
                assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                params.extend([stock, stock])
            else:
                return False, f"Unknown field: {key}"
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(bid)
        sql = f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?"
        if not db_manager.execute_update(sql, tuple(params)):
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_UPDATE", current_operator(), f"book_id={bid} fields={sorted(changes)}")
        return True, "Book information updated successfully. Changes are confirmed in the database."

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan; reservations are cancelled."""
        bid = clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as tx:
                active = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )["c"]
                if active:
                    raise BusinessError("This book has active loans and cannot be deleted.")
                reservations = tx.query(
                    "SELECT RecordId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY RecordId",
                    (bid,),
                )
                for rec in reservations:
                    remove_from_queue(tx, rec["RecordId"], bid)
                tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BOOK_DELETE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_DELETE", current_operator(), f"book_id={bid}")
        return True, f"Book '{book.book_name}' ({bid}) has been deleted."


book_service = BookService()
