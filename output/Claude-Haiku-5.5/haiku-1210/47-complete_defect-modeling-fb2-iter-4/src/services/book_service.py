"""Book catalogue service: CRUD, multi-condition search, and status queries."""
import sqlite3

from services.borrow_service import annotate_records
from utils.database import (ACTIVE_LOAN_CONDITION, ACTIVE_RESERVATION_CONDITION,
                            BusinessRuleError, db_manager, fetch_one)
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Manages book records. Callers (menus) are responsible for permission checks."""

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if bid is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        pt = _clean(publish_time)
        stock_text = "0" if num_storage is None or _clean(num_storage) is None else str(num_storage).strip()

        for ok, msg in (validator.validate_book_name(name),
                        validator.validate_book_id(bid),
                        validator.validate_author(author),
                        validator.validate_category(cat),
                        validator.validate_publisher(pub),
                        validator.validate_non_negative_int(stock_text)):
            if not ok:
                return False, msg
        if pt is not None:
            ok, msg = validator.validate_date(pt)
            if not ok:
                return False, msg
        stock = int(stock_text)
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists."
        rowcount = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat, pub, pt, stock, stock),
        )
        if rowcount != 1:
            return False, "Failed to add the book due to a database error."
        log_operation("ADD_BOOK", None, f"{bid} '{name}' stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None or empty values keep the current value.

        Changing num_storage adjusts the available count by the same delta.
        """
        bid = _clean(book_id)
        if bid is None:
            return False, "Book ID is required."
        new_name = _clean(book_name)
        new_auth = _clean(auth)
        new_cat = _clean(category)
        new_pub = _clean(publisher)
        new_pt = _clean(publish_time)
        stock_value = None
        checks = []
        if new_name is not None:
            checks.append(validator.validate_book_name(new_name))
        if new_auth is not None:
            checks.append(validator.validate_author(new_auth))
        if new_cat is not None:
            checks.append(validator.validate_category(new_cat))
        if new_pub is not None:
            checks.append(validator.validate_publisher(new_pub))
        if new_pt is not None:
            checks.append(validator.validate_date(new_pt))
        if num_storage is not None and _clean(num_storage) is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
            stock_value = int(str(num_storage).strip())
        for ok, msg in checks:
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book ID {bid} not found.")
                total = book["NumStorage"]
                available = book["NumCanBorrow"]
                if stock_value is not None:
                    if stock_value < book["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {book['NumBookinged']} pending reservation(s)."
                        )
                    new_available = available + (stock_value - total)
                    if new_available < 0:
                        raise BusinessRuleError(
                            f"Stock cannot be reduced to {stock_value}: "
                            f"{total - available} copies are currently on loan."
                        )
                    total = stock_value
                    available = new_available
                conn.execute(
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, "
                    "PublishTime = ?, NumStorage = ?, NumCanBorrow = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_name or book["BookName"],
                     new_auth or book["Auth"],
                     new_cat if new_cat is not None else book["Category"],
                     new_pub if new_pub is not None else book["Publisher"],
                     new_pt if new_pt is not None else book["PublishTime"],
                     total, available, bid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("UPDATE_BOOK", str(exc))
            return False, "Update failed due to a database error."
        log_operation("UPDATE_BOOK", None, f"{bid} updated")
        return True, f"Book {bid} updated successfully. Changes have been saved."

    def delete_book(self, book_id):
        """Delete a book. Blocked while copies are on loan or reserved."""
        bid = _clean(book_id)
        if bid is None:
            return False, "Book ID is required."
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book ID {bid} not found.")
                active = fetch_one(
                    conn,
                    f"SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                    f"AND ({ACTIVE_LOAN_CONDITION} OR {ACTIVE_RESERVATION_CONDITION})",
                    (bid,),
                )
                if active["cnt"] > 0:
                    raise BusinessRuleError("This book has active loans or reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("DELETE_BOOK", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_BOOK", None, f"{bid} deleted")
        return True, f"Book '{book['BookName']}' (ID: {bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact. Conditions are ANDed."""
        clauses = []
        params = []
        t = _clean(title)
        if t:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(t)}%")
        a = _clean(author)
        if a:
            clauses.append("Auth = ?")
            params.append(a)
        c = _clean(category)
        if c:
            clauses.append("Category = ?")
            params.append(c)
        b = _clean(book_id)
        if b:
            clauses.append("BookId = ?")
            params.append(b)
        p = _clean(publisher)
        if p:
            clauses.append("Publisher = ?")
            params.append(p)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def get_book_status(self, book_id):
        """Detailed book information with current loans and reservation queue. None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT ub.id, ub.StudentId, u.Name, ub.BorrowTime, ub.BorrowState, ub.ReturnTime, "
            "ub.BookingState FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.id, ub.StudentId, u.Name, ub.BorrowTime, ub.BorrowState, ub.ReturnTime, "
            "ub.BookingState FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            f"WHERE ub.BookId = ? AND {ACTIVE_RESERVATION_CONDITION} ORDER BY ub.BookingState",
            (bid,),
        )
        return {
            "book": book,
            "loans": annotate_records(loans),
            "reservations": reservations,
        }


book_service = BookService()
