"""Book information management and inventory maintenance."""
import sqlite3

from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERRORS = (sqlite3.Error, OSError)

FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def remove_from_queue(tx, student_id, book_id):
    """Remove a reservation from the queue inside an open transaction and keep counters consistent.

    Returns True when a reservation was removed.
    """
    rows = tx.query(
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
    )
    if not rows or int(rows[0]["BookingState"] or 0) <= 0:
        return False
    position = int(rows[0]["BookingState"])
    tx.update(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    tx.update(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    tx.update(
        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    return True


class BookService:
    """CRUD, search and status operations on books."""

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if bid is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book. Duplicate book IDs are rejected. Returns (bool success, str message)."""
        name = _clean(book_name) or ""
        bid = _clean(book_id) or ""
        author = _clean(auth) or ""
        cat = _clean(category)
        pub = _clean(publisher)
        pub_time = _clean(publish_time)
        for valid, error in (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat or ""),
            validator.validate_publisher(pub or ""),
        ):
            if not valid:
                return False, error
        if pub_time is not None:
            valid, error = validator.validate_date(pub_time)
            if not valid:
                return False, error
        try:
            stock = 0 if num_storage in (None, "") else int(num_storage)
        except (TypeError, ValueError):
            return False, "Stock quantity must be a non-negative whole number."
        valid, error = validator.validate_stock(str(stock))
        if not valid:
            return False, error
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use the update function to change its information."
        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat, pub, pub_time, stock, stock),
        )
        if not ok:
            return False, "Adding the book failed because of a database error."
        log_operation("add_book", None, f"book_id={bid}; stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with stock {stock}."

    def update_book(self, book_id, **fields):
        """Update book fields. Empty/None values are ignored. Returns (bool success, str message)."""
        bid = _clean(book_id)
        if bid is None or self.get_book_by_id(bid) is None:
            return False, "Book not found."
        updates = {}
        for key, value in fields.items():
            if key not in FIELD_COLUMNS:
                return False, f"Unknown field: {key}"
            text = _clean(value)
            if text is None:
                continue
            if key == "book_name":
                valid, error = validator.validate_book_title(text)
            elif key == "auth":
                valid, error = validator.validate_author(text)
            elif key == "category":
                valid, error = validator.validate_category(text)
            elif key == "publisher":
                valid, error = validator.validate_publisher(text)
            elif key == "publish_time":
                valid, error = validator.validate_date(text)
            else:
                valid, error = validator.validate_stock(text)
            if not valid:
                return False, error
            updates[key] = int(text) if key == "num_storage" else text
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as tx:
                current = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not current:
                    result = (False, "Book not found.")
                else:
                    row = current[0]
                    pairs = [(FIELD_COLUMNS[key], value) for key, value in updates.items()]
                    result = (True, "")
                    if "num_storage" in updates:
                        new_storage = updates["num_storage"]
                        out_on_loan = int(row["NumStorage"]) - int(row["NumCanBorrow"])
                        if new_storage < out_on_loan or new_storage < int(row["NumBookinged"]):
                            result = (False, f"Stock cannot be lower than {max(out_on_loan, int(row['NumBookinged']))} "
                                             "(copies on loan or reserved).")
                        else:
                            pairs.append(("NumCanBorrow", new_storage - out_on_loan))
                    if result[0]:
                        assignments = ", ".join(f"{column} = ?" for column, _ in pairs)
                        params = [value for _, value in pairs] + [bid]
                        tx.update(
                            f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                            tuple(params),
                        )
                        result = (True, f"Book {bid} updated successfully.")
            if result[0]:
                log_operation("update_book", None, f"book_id={bid}; fields={sorted(updates)}")
            return result
        except DB_ERRORS as exc:
            log_error("update_book", str(exc))
            return False, "Update failed because of a database error."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy (partial match); other fields are exact.
        Returns all books when no criterion is given."""
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{_clean(title)}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookId"
        return db_manager.execute_query(sql, tuple(params))

    def delete_book(self, book_id):
        """Delete a book. Only books without active loans or reservations can be deleted.
        Closed circulation history of the book is removed with it."""
        bid = _clean(book_id)
        if bid is None or self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as tx:
                loans = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )[0]["c"]
                queued = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                )[0]["c"]
                if loans:
                    result = (False, f"Book {bid} has {loans} active loan(s) and cannot be deleted.")
                elif queued:
                    result = (False, f"Book {bid} has {queued} pending reservation(s) and cannot be deleted.")
                else:
                    tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                    tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
                    result = (True, f"Book {bid} was deleted.")
            if result[0]:
                log_operation("delete_book", None, f"book_id={bid}")
            return result
        except DB_ERRORS as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed because of a database error."

    def get_book_status(self, book_id):
        """Detailed book information with current loans and reservation queue. None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (book["BookId"],),
        )
        reservations = db_manager.execute_query(
            "SELECT StudentId, BookingState AS QueuePosition FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
            (book["BookId"],),
        )
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
