"""Book catalogue management: CRUD, search and inventory maintenance."""
from models.records import Record
from services.auth_service import auth_service
from utils.database import BusinessRuleError, db_manager, safe_operation
from utils.logger import log_operation
from utils.validators import validator

DB_FAILURE = "Operation failed due to a database error."

_UPDATABLE = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _clean_optional(value):
    text = _clean(value)
    return text or None


def _escape_like(text):
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


class BookService:
    """Business logic for books and inventory.

    Inventory model: NumStorage is the total number of copies owned, NumCanBorrow is
    the number of copies currently available, NumBookinged is the reservation queue length.
    """

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Record(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Record(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{_escape_like(_clean(title))}%")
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
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName, BookId"
        return [Record(row) for row in db_manager.execute_query(sql, params)]

    @safe_operation(DB_FAILURE)
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all its information. Returns (bool, str)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean_optional(category)
        pub = _clean_optional(publisher)
        pub_time = _clean_optional(publish_time)
        if num_storage is None or _clean(num_storage) == "":
            num_storage = 0
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat or ""),
            validator.validate_publisher(pub or ""),
        ]
        if pub_time:
            checks.append(validator.validate_date(pub_time))
        checks.append(validator.validate_non_negative_int(num_storage))
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(_clean(num_storage))
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat, pub, pub_time, stock, stock))
        log_operation("add book", auth_service.current_student_id(),
                      f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    @safe_operation(DB_FAILURE)
    def update_book(self, book_id, **fields):
        """Update book fields. Keyword fields: book_name, auth, category, publisher,
        publish_time, num_storage. Returns (bool, str)."""
        bid = _clean(book_id)
        if not fields:
            return False, "No changes were provided."
        for key in fields:
            if key not in _UPDATABLE:
                return False, f"Unknown book field '{key}'."
        with db_manager.transaction() as conn:
            rows = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchall()
            if not rows:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            book = rows[0]
            assignments, params = [], []
            new_stock = None
            for key, value in fields.items():
                if key == "book_name":
                    ok, error = validator.validate_book_name(value)
                    new_value = _clean(value)
                elif key == "auth":
                    ok, error = validator.validate_author(value)
                    new_value = _clean(value)
                elif key == "category":
                    ok, error = validator.validate_category(value)
                    new_value = _clean_optional(value)
                elif key == "publisher":
                    ok, error = validator.validate_publisher(value)
                    new_value = _clean_optional(value)
                elif key == "publish_time":
                    new_value = _clean_optional(value)
                    ok, error = (validator.validate_date(new_value) if new_value
                                 else (True, ""))
                else:
                    ok, error = validator.validate_non_negative_int(value)
                    new_value = int(_clean(value)) if ok else None
                if not ok:
                    raise BusinessRuleError(error)
                if key == "num_storage":
                    new_stock = new_value
                else:
                    assignments.append(f"{_UPDATABLE[key]} = ?")
                    params.append(new_value)
            if new_stock is not None:
                delta = new_stock - int(book["NumStorage"])
                new_available = int(book["NumCanBorrow"]) + delta
                if new_available < 0:
                    raise BusinessRuleError(
                        "Cannot reduce stock: fewer copies are available than the reduction.")
                if new_stock < int(book["NumBookinged"]):
                    raise BusinessRuleError(
                        f"Stock cannot be lower than the {book['NumBookinged']} pending reservation(s).")
                assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                params.extend([new_stock, new_available])
            if not assignments:
                raise BusinessRuleError("No changes were provided.")
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            params.append(bid)
            conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        log_operation("update book", auth_service.current_student_id(),
                      f"book_id={bid} fields={','.join(sorted(fields))}")
        return True, f"Book '{bid}' updated successfully."

    @safe_operation(DB_FAILURE)
    def delete_book(self, book_id):
        """Delete a book. The menu asks for confirmation before calling this. Returns (bool, str)."""
        bid = _clean(book_id)
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        book = self.get_book_by_id(bid)
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
        active = int(rows[0]["cnt"]) if rows else 0
        if active:
            return False, f"Cannot delete: {active} copy(ies) are currently on loan."
        db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("delete book", auth_service.current_student_id(),
                      f"book_id={bid} title={book.BookName}")
        return True, f"Book '{book.BookName}' (ID: {bid}) has been deleted."


book_service = BookService()
