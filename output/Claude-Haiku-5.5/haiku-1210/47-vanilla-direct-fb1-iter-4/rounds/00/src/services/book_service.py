"""Book catalogue management: CRUD, search, and inventory maintenance."""
import sqlite3

from utils.database import DB_ERRORS, DB_ERROR_MESSAGE, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator
from services.operator import current_operator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)

_UPDATE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
}


def _clean(value):
    return value.strip() if isinstance(value, str) else value


def _escape_like(text):
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _field_validator(key):
    return {
        "book_name": validator.validate_book_title,
        "auth": validator.validate_author,
        "category": validator.validate_category,
        "publisher": validator.validate_publisher,
        "publish_time": validator.validate_date,
        "num_storage": validator.validate_quantity,
    }[key]


class BookService:
    def get_book_by_id(self, book_id):
        if not isinstance(book_id, str) or book_id == "":
            return None
        rows = db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (book_id,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")

    def search_by_title(self, keyword):
        """Fuzzy search: returns every book whose title contains the keyword."""
        pattern = f"%{_escape_like(keyword)}%"
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookName LIKE ? ESCAPE '!' ORDER BY BookName",
            (pattern,))

    def search_by_author(self, author):
        """Exact search by author."""
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Auth = ? ORDER BY BookName", (author,))

    def search_by_category(self, category):
        """Filter by category (exact)."""
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Category = ? ORDER BY BookName", (category,))

    def search_by_book_id(self, book_id):
        """Exact search by book ID; returns a list with at most one book."""
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (book_id,))

    def search_by_publisher(self, publisher):
        """Exact search by publisher."""
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Publisher = ? ORDER BY BookName", (publisher,))

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (success, message)."""
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category) or None
        publisher = _clean(publisher) or None
        publish_time = _clean(publish_time) or None
        if num_storage is None or num_storage == "":
            num_storage = 0
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_quantity(num_storage),
        ]
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
        for ok, message in checks:
            if not ok:
                return False, message
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID '{book_id}' already exists."
        quantity = int(str(num_storage).strip())
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, quantity, quantity),
            )
        except sqlite3.IntegrityError:
            return False, f"Book ID '{book_id}' already exists."
        except DB_ERRORS as exc:
            log_error("book add", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("book add", current_operator(), f"book_id={book_id}; title={book_name}")
        return True, f"Book '{book_name}' added successfully."

    def update_book(self, book_id, **changes):
        """Update book fields. Allowed keys: book_name, auth, category, publisher,
        publish_time, num_storage. Returns (success, message)."""
        allowed = set(_UPDATE_COLUMNS) | {"num_storage"}
        unknown = set(changes) - allowed
        if unknown:
            return False, f"Unknown field(s): {', '.join(sorted(unknown))}."
        if not changes:
            return False, "No changes were provided."
        cleaned = {key: _clean(value) for key, value in changes.items()}
        for key, value in cleaned.items():
            optional = key in ("category", "publisher", "publish_time") and value in (None, "")
            if optional:
                continue
            ok, message = _field_validator(key)(value if value is not None else "")
            if not ok:
                return False, message
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,)).fetchone()
                if row is None:
                    raise_message = "Book not found."
                    return False, raise_message
                assignments, params = [], []
                for key, value in cleaned.items():
                    if key == "num_storage":
                        new_total = int(str(value).strip())
                        on_loan = row["NumStorage"] - row["NumCanBorrow"]
                        if new_total < on_loan:
                            return False, f"Stock cannot be less than the {on_loan} copies currently on loan."
                        if new_total < row["NumBookinged"]:
                            return False, f"Stock cannot be less than the {row['NumBookinged']} pending reservations."
                        assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                        params += [new_total, new_total - on_loan]
                    else:
                        assignments.append(f"{_UPDATE_COLUMNS[key]} = ?")
                        params.append(None if value in (None, "") else value)
                params.append(book_id)
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params))
        except DB_ERRORS as exc:
            log_error("book update", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("book update", current_operator(), f"book_id={book_id}; fields={sorted(changes)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if row is None:
                    return False, "Book not found."
                title = row["BookName"]
                count = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ?",
                    (book_id,)).fetchone()["total"]
                if count > 0:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DB_ERRORS as exc:
            log_error("book delete", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("book delete", current_operator(), f"book_id={book_id}; title={title}")
        return True, f"Book '{title}' deleted."


book_service = BookService()
