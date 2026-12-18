"""Book catalogue management and inventory maintenance."""
import sqlite3

from models.entities import Book
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR = "Database error: the change was not saved. Please try again."


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    @staticmethod
    def _clean(value) -> str:
        return "" if value is None else str(value).strip()

    def get_book_by_id(self, book_id):
        bid = self._clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search: fuzzy title, exact author/category/book ID/publisher."""
        conditions, params = [], []
        text = self._clean(title)
        if text:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(text)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            cleaned = self._clean(value)
            if cleaned:
                conditions.append(f"{column} = ?")
                params.append(cleaned)
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = self._clean(book_name)
        bid = self._clean(book_id)
        author = self._clean(auth)
        cat = self._clean(category) or None
        pub = self._clean(publisher) or None
        pt = self._clean(publish_time) or None
        qty = self._clean("0" if num_storage is None else num_storage)

        ok, error = validator.validate_text(name, "Book title", 30)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        ok, error = validator.validate_text(author, "Author", 20)
        if not ok:
            return False, error
        ok, error = validator.validate_text(cat, "Category", 10, required=False)
        if not ok:
            return False, error
        ok, error = validator.validate_text(pub, "Publisher", 30, required=False)
        if not ok:
            return False, error
        if pt:
            ok, error = validator.validate_date(pt)
            if not ok:
                return False, error
        ok, error = validator.validate_non_negative_int(qty, "Stock quantity")
        if not ok:
            return False, error
        stock = int(qty)
        try:
            with db_manager.transaction() as conn:
                if db_manager.fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, (f"Book ID {bid} already exists. Use 'Update book' to change "
                                   "its information or import to merge stock.")
                db_manager.run(
                    conn,
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (name, bid, author, cat, pub, pt, stock, stock))
        except sqlite3.Error as exc:
            log_error("add book", f"{bid}: {exc}")
            return False, DB_ERROR
        log_operation("add book", auth_service.actor_id(), f"book_id={bid} stock={stock}")
        return True, f"Book '{name}' (ID {bid}) added with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = self._clean(book_id)
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        updates = {}
        if book_name is not None:
            ok, error = validator.validate_text(book_name, "Book title", 30)
            if not ok:
                return False, error
            updates["BookName"] = self._clean(book_name)
        if auth is not None:
            ok, error = validator.validate_text(auth, "Author", 20)
            if not ok:
                return False, error
            updates["Auth"] = self._clean(auth)
        if category is not None:
            ok, error = validator.validate_text(category, "Category", 10, required=False)
            if not ok:
                return False, error
            updates["Category"] = self._clean(category) or None
        if publisher is not None:
            ok, error = validator.validate_text(publisher, "Publisher", 30, required=False)
            if not ok:
                return False, error
            updates["Publisher"] = self._clean(publisher) or None
        if publish_time is not None:
            pt = self._clean(publish_time)
            if pt:
                ok, error = validator.validate_date(pt)
                if not ok:
                    return False, error
            updates["PublishTime"] = pt or None
        new_total = None
        if num_storage is not None:
            text = self._clean(num_storage)
            ok, error = validator.validate_non_negative_int(text, "Stock quantity")
            if not ok:
                return False, error
            new_total = int(text)
        if not updates and new_total is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                book = db_manager.fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found."
                if new_total is not None:
                    on_loan = max(0, int(book["NumStorage"] or 0) - int(book["NumCanBorrow"] or 0))
                    if new_total < on_loan:
                        return False, (f"Stock cannot be lower than the {on_loan} copy(ies) "
                                       "currently on loan.")
                    if new_total < int(book["NumBookinged"] or 0):
                        return False, "Stock cannot be lower than the number of queued reservations."
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_total - on_loan
                assignments = [f"{column} = ?" for column in updates]
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params = list(updates.values()) + [bid]
                db_manager.run(conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                               params)
        except sqlite3.Error as exc:
            log_error("update book", f"{bid}: {exc}")
            return False, DB_ERROR
        log_operation("update book", auth_service.actor_id(), f"book_id={bid}")
        return True, f"Book {bid} updated successfully."

    def increase_stock(self, book_id, quantity):
        """Merge additional copies into an existing book record."""
        bid = self._clean(book_id)
        try:
            qty = int(self._clean(quantity))
        except ValueError:
            return False, "Quantity must be a whole number."
        if qty <= 0:
            return False, "Quantity must be greater than zero."
        try:
            with db_manager.transaction() as conn:
                if db_manager.fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                    return False, "Book not found."
                db_manager.run(conn, "UPDATE book SET NumStorage = NumStorage + ?, "
                                     "NumCanBorrow = NumCanBorrow + ?, "
                                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                               (qty, qty, bid))
        except sqlite3.Error as exc:
            log_error("increase stock", f"{bid}: {exc}")
            return False, DB_ERROR
        log_operation("increase stock", auth_service.actor_id(), f"book_id={bid} added={qty}")
        return True, f"Added {qty} copies to book {bid}."

    def delete_book(self, book_id):
        bid = self._clean(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                book = db_manager.fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found."
                loans = db_manager.fetch_one(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,))
                if loans and int(loans["c"]) > 0:
                    return False, (f"Cannot delete: {int(loans['c'])} copy(ies) are currently on loan. "
                                   "Wait until they are returned.")
                if int(book["NumBookinged"] or 0) > 0:
                    return False, "Cannot delete: the book has active reservations."
                db_manager.run(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.run(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("delete book", f"{bid}: {exc}")
            return False, DB_ERROR
        log_operation("delete book", auth_service.actor_id(), f"book_id={bid}")
        return True, f"Book {bid} has been deleted."


book_service = BookService()
