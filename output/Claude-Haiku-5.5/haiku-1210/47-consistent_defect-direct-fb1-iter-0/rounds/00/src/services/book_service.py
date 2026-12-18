"""Book information management: CRUD, search, status and low-stock queries."""

import sqlite3

from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

BOOK_COLUMNS = ("BookId, BookName, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged")


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Operations on book records."""

    _UPDATABLE = {
        "book_name": "BookName",
        "auth": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
        "num_storage": "NumStorage",
    }

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 information items. Returns (bool, message)."""
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category)
        pub = clean_text(publisher)
        ptime = clean_text(publish_time)
        stock_text = "0" if num_storage is None or clean_text(num_storage) == "" else clean_text(num_storage)
        checks = (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(ptime),
            validator.validate_non_negative_int(stock_text),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists."
        stock = int(stock_text)
        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat or None, pub or None, ptime or None, stock, stock))
        if not ok:
            return False, "Adding the book failed due to a database error."
        log_operation("ADD_BOOK", "system" if not hasattr(self, "_actor") else self._actor,
                      f"added book {bid} ('{name}') stock={stock}")
        return True, f"Book '{name}' (ID {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; the other fields are exact matches."""
        clauses, params = [], []
        if clean_text(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(clean_text(title))}%")
        if clean_text(author):
            clauses.append("Auth = ?")
            params.append(clean_text(author))
        if clean_text(category):
            clauses.append("Category = ?")
            params.append(clean_text(category))
        if clean_text(book_id):
            clauses.append("BookId = ?")
            params.append(clean_text(book_id))
        if clean_text(publisher):
            clauses.append("Publisher = ?")
            params.append(clean_text(publisher))
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName"
        return db_manager.execute_query(sql, tuple(params))

    def _check_field(self, key, text):
        checks = {
            "book_name": validator.validate_book_title,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_date,
            "num_storage": validator.validate_non_negative_int,
        }
        return checks[key](text)

    def update_book(self, book_id, updates):
        """Update fields given as {key: value}; blank values are ignored.

        Stock changes adjust the available quantity by the same delta.
        Returns (bool, message).
        """
        bid = clean_text(book_id)
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as cur:
                rows = db_manager.fetch(cur, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                book = rows[0]
                old_storage = int(book["NumStorage"] or 0)
                old_available = int(book["NumCanBorrow"] or 0)
                new_storage = old_storage
                assignments, params = [], []
                for key, raw in updates.items():
                    if key not in self._UPDATABLE:
                        return False, f"Field '{key}' cannot be updated."
                    text = clean_text(raw)
                    if text == "":
                        continue
                    ok, error = self._check_field(key, text)
                    if not ok:
                        return False, error
                    if key == "num_storage":
                        new_storage = int(text)
                        continue
                    assignments.append(f"{self._UPDATABLE[key]} = ?")
                    params.append(text)
                if new_storage != old_storage:
                    on_loan = old_storage - old_available
                    new_available = old_available + (new_storage - old_storage)
                    if new_available < 0:
                        return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                    reserved = int(book["NumBookinged"] or 0)
                    if new_storage < reserved:
                        return False, f"Stock cannot be lower than the {reserved} active reservations."
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_storage, new_available]
                if not assignments:
                    return False, "No changes were provided."
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                cur.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params))
            log_operation("UPDATE_BOOK", "system", f"updated book {bid}")
            return True, "Book information updated successfully."
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, message)."""
        bid = clean_text(book_id)
        try:
            with db_manager.transaction() as cur:
                if not db_manager.fetch(cur, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, "Book not found."
                count = db_manager.fetch(cur, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))
                if count[0]["c"] > 0:
                    return False, "This book has circulation records and cannot be deleted."
                cur.execute("DELETE FROM book WHERE BookId = ?", (bid,))
            log_operation("DELETE_BOOK", "system", f"deleted book {bid}")
            return True, "Book deleted successfully."
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."

    def get_book_status(self, book_id):
        """Return book details with current loans, reservation queue and borrow count."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON ub.StudentId = u.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState AS QueueNumber FROM user_book ub "
            "JOIN user u ON ub.StudentId = u.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState", (bid,))
        total = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,))
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "total_borrows": total[0]["c"] if total else 0,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,))


book_service = BookService()
