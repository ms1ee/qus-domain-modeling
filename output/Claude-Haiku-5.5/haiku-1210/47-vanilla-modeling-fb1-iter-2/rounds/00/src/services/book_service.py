"""Book catalogue service: CRUD operations and multi-condition search."""

from models.book import Book
from services.auth_service import auth_service
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}
OPTIONAL_FIELDS = {"category", "publisher", "publish_time"}


def _operator():
    user = auth_service.current_user
    return user.student_id if user else None


def _validate_field(field, value):
    if field == "book_name":
        return validator.validate_book_name(value)
    if field == "author":
        return validator.validate_author(value)
    if field == "category":
        return validator.validate_category(value)
    if field == "publisher":
        return validator.validate_publisher(value)
    if field == "publish_time":
        return validator.validate_date(value)
    if field == "num_storage":
        return validator.validate_stock(value)
    return False, f"Field '{field}' cannot be updated."


class BookService:
    """Book catalogue operations. Permission checks are done by the menus."""

    def _fetch(self, sql, params=()):
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def get_book_by_id(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return self._fetch("SELECT * FROM book ORDER BY BookName, BookId")

    def count_books(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return int(rows[0]["c"]) if rows else 0

    def search_by_title(self, keyword):
        """Fuzzy match: every book whose title contains the keyword."""
        kw = (keyword or "").strip()
        if not kw:
            return []
        escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._fetch(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName, BookId",
            (f"%{escaped}%",),
        )

    def search_by_author(self, author):
        """Exact match on author."""
        value = (author or "").strip()
        if not value:
            return []
        return self._fetch("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (value,))

    def search_by_category(self, category):
        """Books in the given category."""
        value = (category or "").strip()
        if not value:
            return []
        return self._fetch("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (value,))

    def search_by_publisher(self, publisher):
        """Books from the given publisher."""
        value = (publisher or "").strip()
        if not value:
            return []
        return self._fetch("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (value,))

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (success, message)."""
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_stock(num_storage),
        ]
        if category not in (None, ""):
            checks.append(validator.validate_category(category))
        if publisher not in (None, ""):
            checks.append(validator.validate_publisher(publisher))
        if publish_time not in (None, ""):
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg
        bid = str(book_id).strip()
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        stock = int(str(num_storage).strip())
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    str(book_name).strip(),
                    bid,
                    str(auth).strip(),
                    (str(category).strip() or None) if category else None,
                    (str(publisher).strip() or None) if publisher else None,
                    (str(publish_time).strip() or None) if publish_time else None,
                    stock,
                    stock,
                ),
            )
        except DatabaseError:
            return False, "Book could not be added because of a database error."
        log_operation("ADD_BOOK", _operator(), f"book {bid} '{str(book_name).strip()}' added")
        return True, f"Book '{str(book_name).strip()}' (ID {bid}) added successfully."

    def update_book(self, book_id, **fields):
        """Update book fields. Accepts: book_name, author, category, publisher, publish_time, num_storage."""
        bid = "" if book_id is None else str(book_id).strip()
        if not fields:
            return False, "No changes were provided."
        normalized = {}
        for field, value in fields.items():
            if field not in UPDATABLE_COLUMNS:
                return False, f"Field '{field}' cannot be updated."
            text = "" if value is None else str(value).strip()
            if text == "" and field in OPTIONAL_FIELDS:
                normalized[field] = None
                continue
            ok, msg = _validate_field(field, text)
            if not ok:
                return False, msg
            normalized[field] = int(text) if field == "num_storage" else text
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                assignments, params = [], []
                for field, value in normalized.items():
                    if field == "num_storage":
                        new_storage = value
                        on_loan = int(row["NumStorage"] or 0) - int(row["NumCanBorrow"] or 0)
                        if new_storage < on_loan:
                            raise BusinessError(
                                f"Stock cannot be lower than the {on_loan} copies currently on loan."
                            )
                        if new_storage < int(row["NumBookinged"] or 0):
                            raise BusinessError("Stock cannot be lower than the number of pending reservations.")
                        assignments.append("NumCanBorrow = ?")
                        params.append(new_storage - on_loan)
                    assignments.append(f"{UPDATABLE_COLUMNS[field]} = ?")
                    params.append(value)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    (*params, bid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_BOOK", _operator(), f"book {bid} modified: {', '.join(normalized)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = "" if book_id is None else str(book_id).strip()
        title = bid
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                title = row["BookName"]
                count = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["c"]
                if count:
                    raise BusinessError("This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_BOOK", _operator(), f"book {bid} '{title}' deleted")
        return True, f"Book '{title}' has been deleted."


book_service = BookService()
