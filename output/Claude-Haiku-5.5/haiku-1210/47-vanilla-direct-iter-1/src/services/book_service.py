"""Book catalogue management and inventory maintenance.

Inventory model:
  NumStorage    - total copies owned by the library.
  NumCanBorrow  - copies currently on the shelf and available for loan.
  NumBookinged  - reservations waiting in the queue (never more than NumStorage).
"""
import sqlite3

from services.auth_service import auth_service
from utils.database import (DB_ERROR_MESSAGE, BusinessRuleError, DatabaseError, db_manager, fetch_one)
from utils.logger import log_error, log_operation
from utils.validators import validator

_UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def apply_inventory_change(conn, book_id, available_delta=0, reserved_delta=0):
    """Adjust available/reserved counts inside an open transaction and enforce inventory constraints."""
    row = fetch_one(conn, "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,))
    if row is None:
        raise BusinessRuleError("Book not found.")
    new_available = row["NumCanBorrow"] + available_delta
    new_reserved = row["NumBookinged"] + reserved_delta
    if not 0 <= new_available <= row["NumStorage"]:
        raise BusinessRuleError("Inventory check failed: available quantity is out of range.")
    if not 0 <= new_reserved <= row["NumStorage"]:
        raise BusinessRuleError("Inventory check failed: reservation quantity is out of range.")
    conn.execute(
        "UPDATE book SET NumCanBorrow = ?, NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (new_available, new_reserved, book_id),
    )


class BookService:
    """CRUD, search and status queries for books."""

    @staticmethod
    def _normalise_field(field, value):
        """Validate one book field. Returns (ok, error, normalised_value)."""
        if field == "book_name":
            ok, err = validator.validate_book_name(value)
        elif field == "auth":
            ok, err = validator.validate_author(value)
        elif field == "category":
            ok, err = validator.validate_category(value)
        elif field == "publisher":
            ok, err = validator.validate_publisher(value)
        elif field == "publish_time":
            ok, err = validator.validate_optional_date(value)
        elif field == "num_storage":
            ok, err = validator.validate_stock(value)
        else:
            return False, f"Unknown field '{field}'.", None
        if not ok:
            return False, err, None
        text = "" if value is None else str(value).strip()
        if field == "num_storage":
            return True, "", int(text)
        return True, "", (text or None)

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Book IDs must be unique."""
        bid = "" if book_id is None else str(book_id).strip()
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        stock_text = "0" if num_storage in (None, "") else str(num_storage).strip()
        raw_fields = (
            ("book_name", book_name), ("auth", auth), ("category", category),
            ("publisher", publisher), ("publish_time", publish_time), ("num_storage", stock_text),
        )
        values = {}
        for field, raw in raw_fields:
            ok, err, normalised = self._normalise_field(field, raw)
            if not ok:
                return False, err
            values[field] = normalised
        if values["book_name"] is None or values["auth"] is None:
            return False, "Book title and author are required."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT 1 AS found FROM book WHERE BookId = ?", (bid,)) is not None:
                    raise BusinessRuleError(f"Book ID '{bid}' already exists.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (values["book_name"], bid, values["auth"], values["category"], values["publisher"],
                     values["publish_time"], values["num_storage"], values["num_storage"]),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("add_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("add_book", auth_service.operator_id(),
                      f"added {bid} '{values['book_name']}' with {values['num_storage']} copies")
        return True, (f"Book '{values['book_name']}' (ID {bid}) was added successfully "
                      f"with {values['num_storage']} copies.")

    def get_book_by_id(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
        return int(rows[0]["cnt"]) if rows else 0

    @staticmethod
    def _search(where, params):
        return db_manager.execute_query(f"SELECT * FROM book WHERE {where} ORDER BY BookId", params)

    def search_by_title(self, keyword):
        """Fuzzy search: all books whose title contains the keyword."""
        text = "" if keyword is None else str(keyword).strip()
        if not text:
            return []
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._search("BookName LIKE ? ESCAPE '\\'", (f"%{escaped}%",))

    def search_by_author(self, author):
        text = "" if author is None else str(author).strip()
        return self._search("Auth = ?", (text,)) if text else []

    def search_by_category(self, category):
        text = "" if category is None else str(category).strip()
        return self._search("Category = ?", (text,)) if text else []

    def search_by_book_id(self, book_id):
        text = "" if book_id is None else str(book_id).strip()
        return self._search("BookId = ?", (text,)) if text else []

    def search_by_publisher(self, publisher):
        text = "" if publisher is None else str(publisher).strip()
        return self._search("Publisher = ?", (text,)) if text else []

    def update_book(self, book_id, **changes):
        """Update any of: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = "" if book_id is None else str(book_id).strip()
        unknown = [key for key in changes if key not in _UPDATABLE_COLUMNS]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}."
        updates = {}
        for field, raw in changes.items():
            if raw is None:
                continue
            ok, err, normalised = self._normalise_field(field, raw if field != "num_storage" else str(raw))
            if not ok:
                return False, err
            updates[field] = normalised
        if not updates:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                assignments = {_UPDATABLE_COLUMNS[field]: value for field, value in updates.items()}
                if "num_storage" in updates:
                    total = updates["num_storage"]
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if total < on_loan:
                        raise BusinessRuleError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                    if total < row["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {row['NumBookinged']} pending reservations.")
                    assignments["NumCanBorrow"] = total - on_loan
                columns = ", ".join(f"{column} = ?" for column in assignments)
                conn.execute(f"UPDATE book SET {columns}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                             (*assignments.values(), bid))
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("update_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("update_book", auth_service.operator_id(), f"updated {bid}: {', '.join(updates)}")
        return True, f"Book '{bid}' was updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books without any circulation records may be deleted."""
        bid = "" if book_id is None else str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT 1 AS found FROM book WHERE BookId = ?", (bid,)) is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                records = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?",
                                    (bid,))["cnt"]
                if records:
                    raise BusinessRuleError("This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("delete_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("delete_book", auth_service.operator_id(), f"deleted book {bid}")
        return True, f"Book '{bid}' has been deleted."

    def get_book_status(self, book_id):
        """Return the book with its current loans and reservation queue, or None if missing."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (book["BookId"],))
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (book["BookId"],))
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
