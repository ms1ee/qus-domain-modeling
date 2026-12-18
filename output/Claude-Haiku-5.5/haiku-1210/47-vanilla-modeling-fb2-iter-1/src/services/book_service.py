"""Book management: CRUD, search, status, and inventory fields."""

import sqlite3

from models.book import Book
from utils.database import RuleViolation, db_manager, query_on, update_on  # noqa: F401
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."

_SEARCH_CONDITIONS = {
    "title": "BookName LIKE ?",
    "author": "Auth = ?",
    "category": "Category = ?",
    "book_id": "BookId = ?",
    "publisher": "Publisher = ?",
}


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


class BookService:
    """Operations on the ``book`` table, including inventory fields.

    Inventory semantics:
      * NumStorage: stock quantity; decreases on borrow, increases on return.
      * NumCanBorrow: copies available for loan (kept in step with stock).
      * NumBookinged: number of users waiting in the reservation queue.
    """

    def __init__(self, db=None):
        self.db = db or db_manager

    def _scalar(self, sql, params=()):
        rows = self.db.execute_query(sql, params)
        if not rows:
            return None
        return int(rows[0]["c"] or 0)

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = self.db.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list:
        rows = self.db.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def count_books(self) -> int:
        return self._scalar("SELECT COUNT(*) AS c FROM book") or 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        when = _clean(publish_time)
        stock_value = 0 if num_storage in (None, "") else num_storage
        for ok, message in (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(when),
            validator.validate_stock(stock_value),
        ):
            if not ok:
                return False, message
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        stock = int(stock_value)
        saved = self.db.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat or None, pub or None, when or None, stock, stock),
        )
        if not saved:
            return False, DB_ERROR_MESSAGE
        log_operation("add book", "admin", f"book_id={bid}, title={name}, stock={stock}")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def update_book(self, book_id, **changes):
        bid = _clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        assignments = []
        params = []
        for key, value in changes.items():
            if key == "num_storage":
                ok, message = validator.validate_stock(value)
                if not ok:
                    return False, message
                new_stock = int(value)
                loans = self._scalar(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ) or 0
                if book.num_bookinged > new_stock + loans:
                    return False, "Stock cannot be reduced below the number of users in the reservation queue."
                assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                params.extend([new_stock, new_stock])
                continue
            column_check = {
                "book_name": ("BookName", validator.validate_book_name),
                "auth": ("Auth", validator.validate_author),
                "category": ("Category", validator.validate_category),
                "publisher": ("Publisher", validator.validate_publisher),
                "publish_time": ("PublishTime", validator.validate_optional_date),
            }.get(key)
            if column_check is None:
                return False, f"Unknown field: {key}."
            column, check = column_check
            text = _clean(value)
            ok, message = check(text)
            if not ok:
                return False, message
            assignments.append(f"{column} = ?")
            params.append(text or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(bid)
        sql = f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?"
        if not self.db.execute_update(sql, tuple(params)):
            return False, DB_ERROR_MESSAGE
        log_operation("update book", "admin", f"book_id={bid}, fields={list(changes)}")
        return True, f"Book '{bid}' updated successfully. Modification saved."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        records = self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))
        if records is None:
            return False, DB_ERROR_MESSAGE
        if records > 0:
            return False, "Cannot delete this book: it has circulation records."
        if not self.db.execute_update("DELETE FROM book WHERE BookId = ?", (bid,)):
            return False, DB_ERROR_MESSAGE
        log_operation("delete book", "admin", f"book_id={bid}")
        return True, f"Book '{bid}' deleted."

    def search_books(self, mode, keyword) -> list:
        text = _clean(keyword)
        if not text or mode not in _SEARCH_CONDITIONS:
            return []
        param = f"%{text}%" if mode == "title" else text
        rows = self.db.execute_query(
            f"SELECT * FROM book WHERE {_SEARCH_CONDITIONS[mode]} ORDER BY BookId", (param,)
        )
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        bid = _clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return None
        loans = self.db.execute_query(
            "SELECT ub.StudentId, ub.BorrowTime, u.Name AS UserName FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        reservations = self.db.execute_query(
            "SELECT ub.StudentId, ub.BookingState, u.Name AS UserName FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 AND ub.BorrowState = 0 "
            "ORDER BY ub.BookingState",
            (bid,),
        )
        returned = self._scalar(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState = 0 AND ReturnTime IS NOT NULL",
            (bid,),
        ) or 0
        return {"book": book, "loans": loans, "reservations": reservations, "returned_count": returned}


book_service = BookService()
