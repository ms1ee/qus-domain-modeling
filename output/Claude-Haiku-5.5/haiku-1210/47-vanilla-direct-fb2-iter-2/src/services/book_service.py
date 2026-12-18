"""Book catalogue service: CRUD, multi-condition search, status and inventory fields."""
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _actor():
    return auth_service.current_student_id() or "anonymous"


def _like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book information management. Permission checks are performed by the menus."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        if num_storage is None:
            num_storage = 0
        checks = (
            validator.validate_book_id(book_id),
            validator.validate_book_name(book_name),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_publish_time(publish_time),
            validator.validate_quantity(num_storage),
        )
        for ok, message in checks:
            if not ok:
                return False, message
        book_id = str(book_id).strip()
        category = category or None
        publisher = publisher or None
        publish_time = publish_time or None
        quantity = int(str(num_storage).strip())
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM book WHERE BookId = ?", (book_id,))
                if cur.fetchone() is not None:
                    return False, f"Book ID '{book_id}' already exists."
                cur.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (book_name, book_id, auth, category, publisher, publish_time, quantity, quantity),
                )
            log_operation("ADD_BOOK", _actor(), f"added book {book_id} '{book_name}' stock={quantity}")
            return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {quantity} copies."
        except Exception as exc:
            log_error("ADD_BOOK", str(exc))
            return False, "Failed to add the book due to a system error."

    def get_book_by_id(self, book_id):
        """Return the unique book row for book_id, or None."""
        if not book_id:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id),))
        return rows[0] if rows else None

    def get_all_books(self) -> list:
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list:
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions, params = [], []
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(str(title))}%")
        if author:
            conditions.append("Auth = ?")
            params.append(str(author))
        if category:
            conditions.append("Category = ?")
            params.append(str(category))
        if book_id:
            conditions.append("BookId = ?")
            params.append(str(book_id))
        if publisher:
            conditions.append("Publisher = ?")
            params.append(str(publisher))
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        return db_manager.execute_query(f"SELECT * FROM book{where} ORDER BY BookName, BookId", params)

    def update_book(self, book_id, **fields):
        """Update book fields. Keyword names: book_name, auth, category, publisher, publish_time, num_storage."""
        if not fields:
            return False, "No changes were provided."
        unknown = set(fields) - set(UPDATABLE_FIELDS)
        if unknown:
            return False, f"Unknown field(s): {', '.join(sorted(unknown))}."
        checks = {
            "book_name": validator.validate_book_name,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_publish_time,
            "num_storage": validator.validate_quantity,
        }
        for key, value in fields.items():
            ok, message = checks[key](value)
            if not ok:
                return False, message
        normalized = {}
        for key, value in fields.items():
            if key == "num_storage":
                normalized[key] = int(str(value).strip())
            elif key in ("category", "publisher", "publish_time"):
                normalized[key] = value if (value is not None and str(value).strip() != "") else None
            else:
                normalized[key] = value
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT * FROM book WHERE BookId = ?", (str(book_id),))
                row = cur.fetchone()
                if row is None:
                    return False, "Book not found."
                assignments, params = [], []
                for key, value in normalized.items():
                    if key == "num_storage":
                        continue
                    assignments.append(f"{UPDATABLE_FIELDS[key]} = ?")
                    params.append(value)
                if "num_storage" in normalized:
                    new_total = normalized["num_storage"]
                    delta = new_total - int(row["NumStorage"] or 0)
                    new_available = max(0, min(new_total, int(row["NumCanBorrow"] or 0) + delta))
                    new_reserved = min(int(row["NumBookinged"] or 0), new_total)
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?", "NumBookinged = ?"]
                    params += [new_total, new_available, new_reserved]
                if assignments:
                    cur.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                                (*params, str(book_id)))
            log_operation("UPDATE_BOOK", _actor(), f"updated book {book_id}: {', '.join(normalized)}")
            return True, f"Book '{book_id}' updated successfully."
        except Exception as exc:
            log_error("UPDATE_BOOK", str(exc))
            return False, "Update failed due to a system error."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Confirmation is handled by the menu."""
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM book WHERE BookId = ?", (str(book_id),))
                if cur.fetchone() is None:
                    return False, "Book not found."
                cur.execute("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (str(book_id),))
                if int(cur.fetchone()["c"]) > 0:
                    return False, "This book has circulation records and cannot be deleted."
                cur.execute("DELETE FROM book WHERE BookId = ?", (str(book_id),))
            log_operation("DELETE_BOOK", _actor(), f"deleted book {book_id}")
            return True, f"Book '{book_id}' deleted successfully."
        except Exception as exc:
            log_error("DELETE_BOOK", str(exc))
            return False, "Deletion failed due to a system error."

    def get_book_status(self, book_id):
        """Return {'book', 'loans', 'queue'} for a book, or None if it does not exist."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (str(book_id),),
        )
        queue = db_manager.execute_query(
            "SELECT StudentId, BookingState AS QueuePosition FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
            (str(book_id),),
        )
        return {"book": book, "loans": loans, "queue": queue}


book_service = BookService()
