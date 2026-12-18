"""Book management: CRUD, inventory maintenance and multi-condition search."""
import sqlite3

from services.auth_service import current_actor
from utils.database import BusinessRuleError, GENERIC_DB_ERROR, db_manager
from utils.logger import log_error, log_operation
from utils.validators import parse_non_negative_int, validator

FIELD_MAP = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book CRUD, inventory and search operations."""

    def _clean_field(self, key, value):
        """Validate one book field. Returns (ok, message, cleaned_value)."""
        if key == "num_storage":
            number = parse_non_negative_int(value)
            if number is None:
                return False, "Stock quantity must be a non-negative whole number.", None
            return True, "", number
        text = "" if value is None else str(value).strip()
        rules = {
            "book_name": validator.validate_book_title,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_optional_date,
        }
        ok, msg = rules[key](text)
        if not ok:
            return False, msg, None
        return True, "", (text or None)

    def get_book_by_id(self, book_id):
        if not book_id:
            return None
        rows = db_manager.execute_query(
            "SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),)
        )
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (bool success, str message)."""
        book_id = "" if book_id is None else str(book_id).strip()
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        ok, msg, name = self._clean_field("book_name", book_name)
        if not ok:
            return False, msg
        ok, msg, author = self._clean_field("auth", auth)
        if not ok:
            return False, msg
        ok, msg, cat = self._clean_field("category", category)
        if not ok:
            return False, msg
        ok, msg, pub = self._clean_field("publisher", publisher)
        if not ok:
            return False, msg
        ok, msg, ptime = self._clean_field("publish_time", publish_time)
        if not ok:
            return False, msg
        stock_input = 0 if num_storage in (None, "") else num_storage
        ok, msg, stock = self._clean_field("num_storage", stock_input)
        if not ok:
            return False, msg
        if self.get_book_by_id(book_id) is not None:
            return False, f"A book with ID '{book_id}' already exists. Use update to change it."
        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, book_id, author, cat, pub, ptime, stock, stock),
        )
        if not ok:
            return False, GENERIC_DB_ERROR
        log_operation("ADD_BOOK", current_actor(), f"book={book_id} title={name} stock={stock}")
        return True, f"Book '{name}' (ID {book_id}) added with {stock} copies."

    def update_book(self, book_id, **changes):
        """Update fields: book_name, auth, category, publisher, publish_time, num_storage.
        Empty optional values clear the field. Returns (bool success, str message)."""
        book_id = "" if book_id is None else str(book_id).strip()
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        if not changes:
            return False, "No changes were specified."
        updates = {}
        for key, value in changes.items():
            if key not in FIELD_MAP:
                return False, f"Unknown book field '{key}'."
            ok, msg, cleaned = self._clean_field(key, value)
            if not ok:
                return False, msg
            updates[key] = cleaned
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,),
                ).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                assignments, params = [], []
                if "num_storage" in updates:
                    new_storage = updates.pop("num_storage")
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_storage < on_loan:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                    if new_storage < row["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {row['NumBookinged']} pending reservations.")
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_storage, new_storage - on_loan]
                for key, value in updates.items():
                    assignments.append(f"{FIELD_MAP[key]} = ?")
                    params.append(value)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(book_id)
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params)
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("UPDATE_BOOK", str(exc))
            return False, GENERIC_DB_ERROR
        log_operation("UPDATE_BOOK", current_actor(), f"book={book_id} changes={sorted(changes)}")
        return True, f"Book {book_id} updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, str)."""
        book_id = "" if book_id is None else str(book_id).strip()
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                records = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book_id,)
                ).fetchone()["c"]
                if records:
                    raise BusinessRuleError(
                        "This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("DELETE_BOOK", str(exc))
            return False, GENERIC_DB_ERROR
        log_operation("DELETE_BOOK", current_actor(), f"book={book_id}")
        return True, f"Book {book_id} has been deleted."

    # ----- search -----
    def search_by_title(self, keyword):
        """Fuzzy title search (partial match)."""
        kw = "" if keyword is None else str(keyword).strip()
        return db_manager.execute_query(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{_like_escape(kw)}%",),
        )

    def search_by_author(self, author):
        """Exact author match."""
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (str(author or "").strip(),)
        )

    def search_by_category(self, category):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Category = ? ORDER BY BookName", (str(category or "").strip(),)
        )

    def search_by_book_id(self, book_id):
        """Exact book ID match (returns at most one record)."""
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Publisher = ? ORDER BY BookName",
            (str(publisher or "").strip(),),
        )


book_service = BookService()
