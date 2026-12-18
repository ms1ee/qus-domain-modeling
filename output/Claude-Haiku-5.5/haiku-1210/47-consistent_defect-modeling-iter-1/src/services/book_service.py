"""Book catalogue service: CRUD, multi-condition search and inventory maintenance.

Inventory model:
  NumStorage   - total copies owned by the library
  NumCanBorrow - copies currently available for loan
  NumBookinged - reservations waiting in the queue
"""
from models.entities import Book
from services.auth_service import auth_service
from utils.database import GENERIC_DB_MESSAGE, DatabaseError, TransactionAbort, db_manager
from utils.logger import log_operation
from utils.validators import validator

COLUMN_MAP = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _operator():
    user = auth_service.current_user
    return user.student_id if user else "system"


def parse_quantity(value):
    """Return (quantity, error_message). Empty values mean 0."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return 0, ""
    if isinstance(value, bool):
        return None, "Stock quantity must be a non-negative integer."
    if isinstance(value, int):
        number = value
    else:
        text = str(value).strip()
        if not text.isdigit():
            return None, "Stock quantity must be a non-negative integer."
        number = int(text)
    if number < 0:
        return None, "Stock quantity must be a non-negative integer."
    if number > 1_000_000:
        return None, "Stock quantity is too large."
    return number, ""


class BookService:
    @staticmethod
    def _check_fields(name, author, category, publisher, publish_time):
        checks = [
            validator.validate_text(name, "Book title", 30),
            validator.validate_text(author, "Author", 20),
            validator.validate_text(category, "Category", 10, required=False),
            validator.validate_text(publisher, "Publisher", 30, required=False),
        ]
        for ok, msg in checks:
            if not ok:
                return msg
        if publish_time:
            ok, msg = validator.validate_date(publish_time)
            if not ok:
                return msg
        return ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book. Returns (bool success, str message)."""
        name = _clean(book_name)
        book_code = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        when = _clean(publish_time) or None

        ok, msg = validator.validate_book_id(book_code)
        if not ok:
            return False, msg
        error = self._check_fields(name, author, cat, pub, when)
        if error:
            return False, error
        qty, error = parse_quantity(num_storage)
        if error:
            return False, error

        try:
            with db_manager.transaction() as tx:
                existing = tx.query("SELECT BookName, Auth FROM book WHERE BookId = ?", (book_code,))
                if existing:
                    same = existing[0]["BookName"] == name and existing[0]["Auth"] == author
                    if not same:
                        raise TransactionAbort(
                            "This book ID is already used by a different book (title or author differs)."
                        )
                    tx.execute(
                        "UPDATE book SET NumStorage = NumStorage + ?, NumCanBorrow = NumCanBorrow + ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (qty, qty, book_code),
                    )
                    message = f"Book ID already exists for this title and author; {qty} copies added to stock."
                else:
                    tx.execute(
                        "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                        "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                        (name, book_code, author, cat, pub, when, qty, qty),
                    )
                    message = f"Book '{name}' added successfully with {qty} copies in stock."
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        log_operation("ADD_BOOK", _operator(), f"Book {book_code} '{name}' stock change: +{qty}")
        return True, message

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches."""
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
            return []
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName"
        rows = db_manager.execute_query(sql, params)
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, **changes):
        """Update book fields. Keys: book_name, auth, category, publisher, publish_time, num_storage."""
        book_code = _clean(book_id)
        if not changes:
            return False, "No changes were specified."
        normalized = {}
        for key, raw in changes.items():
            if key not in COLUMN_MAP:
                return False, f"Field '{key}' cannot be updated."
            if key == "num_storage":
                qty, error = parse_quantity(raw)
                if error:
                    return False, error
                normalized[key] = qty
                continue
            text = _clean(raw)
            if key == "book_name":
                ok, msg = validator.validate_text(text, "Book title", 30)
            elif key == "auth":
                ok, msg = validator.validate_text(text, "Author", 20)
            elif key == "category":
                ok, msg = validator.validate_text(text, "Category", 10, required=False)
            elif key == "publisher":
                ok, msg = validator.validate_text(text, "Publisher", 30, required=False)
            else:
                ok, msg = validator.validate_date(text) if text else (True, "")
            if not ok:
                return False, msg
            normalized[key] = text or None

        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (book_code,))
                if not rows:
                    raise TransactionAbort("Book not found.")
                current = rows[0]
                sets, params = [], []
                for key, value in normalized.items():
                    if key == "num_storage":
                        borrowed = (current["NumStorage"] or 0) - (current["NumCanBorrow"] or 0)
                        if value < borrowed:
                            raise TransactionAbort(
                                f"Stock cannot be lower than the {borrowed} copies currently on loan."
                            )
                        if value < (current["NumBookinged"] or 0):
                            raise TransactionAbort("Stock cannot be lower than the number of reservations.")
                        sets += ["NumStorage = ?", "NumCanBorrow = ?"]
                        params += [value, value - borrowed]
                    else:
                        sets.append(f"{COLUMN_MAP[key]} = ?")
                        params.append(value)
                tx.execute(
                    f"UPDATE book SET {', '.join(sets)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(params) + (book_code,),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        log_operation("UPDATE_BOOK", _operator(), f"Updated book {book_code}: {', '.join(normalized)}")
        return True, f"Book {book_code} updated successfully. Changes have been saved."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, str)."""
        book_code = _clean(book_id)
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT BookName FROM book WHERE BookId = ?", (book_code,))
                if not rows:
                    raise TransactionAbort("Book not found.")
                count = tx.query("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book_code,))[0]["c"]
                if int(count or 0) > 0:
                    raise TransactionAbort("This book has circulation records and cannot be deleted.")
                tx.execute("DELETE FROM book WHERE BookId = ?", (book_code,))
                name = rows[0]["BookName"]
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        log_operation("DELETE_BOOK", _operator(), f"Deleted book {book_code} '{name}'")
        return True, f"Book '{name}' ({book_code}) has been deleted."


book_service = BookService()
