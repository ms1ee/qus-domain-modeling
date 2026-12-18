"""Book information management service."""
import sqlite3

from utils.database import db_manager, fetch_all
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."
BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")
UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    @staticmethod
    def _norm(value):
        return "" if value is None else str(value).strip()

    def get_book_by_id(self, book_id):
        bid = self._norm(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches."""
        conditions, params = [], []
        if title and self._norm(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(self._norm(title))}%")
        if author and self._norm(author):
            conditions.append("Auth = ?")
            params.append(self._norm(author))
        if category and self._norm(category):
            conditions.append("Category = ?")
            params.append(self._norm(category))
        if book_id and self._norm(book_id):
            conditions.append("BookId = ?")
            params.append(self._norm(book_id))
        if publisher and self._norm(publisher):
            conditions.append("Publisher = ?")
            params.append(self._norm(publisher))
        if not conditions:
            return self.get_all_books()
        sql = f"SELECT {BOOK_COLUMNS} FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName"
        return db_manager.execute_query(sql, params)

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = self._norm(book_name)
        bid = self._norm(book_id)
        au = self._norm(auth)
        cat = self._norm(category) or None
        pub = self._norm(publisher) or None
        pt = self._norm(publish_time) or None

        ok, err = validator.validate_book_title(name)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        ok, err = validator.validate_author(au)
        if not ok:
            return False, err
        if cat:
            ok, err = validator.validate_category(cat)
            if not ok:
                return False, err
        if pub:
            ok, err = validator.validate_publisher(pub)
            if not ok:
                return False, err
        if pt:
            ok, err = validator.validate_date(pt)
            if not ok:
                return False, err
        if num_storage is None:
            num_storage = 0
        ok, err = validator.validate_stock(num_storage)
        if not ok:
            return False, err
        stock = int(str(num_storage).strip())

        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use the update function to modify it."

        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, au, cat, pub, pt, stock, stock))
        if not ok:
            return False, DB_ERROR_MESSAGE
        log_operation("book added", None, f"id={bid}, title={name}, stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, **fields):
        """Update any of: book_name, auth, category, publisher, publish_time, num_storage.

        None values are ignored. Empty optional text clears the field.
        """
        bid = self._norm(book_id)
        if not bid or self.get_book_by_id(bid) is None:
            return False, "Book not found."
        assignments, params = [], []
        new_total = None
        for key, value in fields.items():
            if key not in UPDATABLE_FIELDS:
                return False, f"Field '{key}' cannot be updated."
            if value is None:
                continue
            ok, err = True, ""
            if key == "book_name":
                ok, err = validator.validate_book_title(value)
                value = self._norm(value)
            elif key == "auth":
                ok, err = validator.validate_author(value)
                value = self._norm(value)
            elif key == "category":
                value = self._norm(value) or None
                if value:
                    ok, err = validator.validate_category(value)
            elif key == "publisher":
                value = self._norm(value) or None
                if value:
                    ok, err = validator.validate_publisher(value)
            elif key == "publish_time":
                value = self._norm(value) or None
                if value:
                    ok, err = validator.validate_date(value)
            elif key == "num_storage":
                ok, err = validator.validate_stock(value)
                if ok:
                    new_total = int(str(value).strip())
                    value = new_total
            if not ok:
                return False, err
            assignments.append(f"{UPDATABLE_FIELDS[key]} = ?")
            params.append(value)
        if not assignments:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn,
                                 "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                                 (bid,))
                if not rows:
                    return False, "Book not found."
                current = rows[0]
                if new_total is not None:
                    on_loan = current["NumStorage"] - current["NumCanBorrow"]
                    if new_total < on_loan:
                        return False, f"Total stock cannot be below the {on_loan} copy(ies) currently on loan."
                    if new_total < current["NumBookinged"]:
                        return False, (f"Total stock cannot be below the {current['NumBookinged']} "
                                       "active reservation(s).")
                    assignments.append("NumCanBorrow = ?")
                    params.append(new_total - on_loan)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                             tuple(params) + (bid,))
        except sqlite3.Error as exc:
            log_error("update book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("book updated", None, f"id={bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        bid = self._norm(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn,
                                 "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                                 (bid,))
                if not rows:
                    return False, "Book not found."
                row = rows[0]
                if row["NumCanBorrow"] != row["NumStorage"] or row["NumBookinged"] > 0:
                    return False, "Book cannot be deleted: it has active loans or reservations."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("delete book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("book deleted", None, f"id={bid}")
        return True, f"Book '{bid}' has been deleted."

    def get_book_status(self, book_id):
        """Detailed book information with current loans and the reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))
        reservations = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (bid,))
        times = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,))
        result = dict(book)
        result["loans"] = loans
        result["reservations"] = reservations
        result["times_borrowed"] = times[0]["c"] if times else 0
        return result


book_service = BookService()
