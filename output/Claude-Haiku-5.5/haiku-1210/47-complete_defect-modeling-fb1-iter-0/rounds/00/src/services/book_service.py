"""Book catalogue management: CRUD, multi-condition search and stock constraints."""
from models.book import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_one
from utils.logger import log_operation
from utils.validators import clean_text, validator

COLUMN_MAP = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}

FIELD_VALIDATORS = {
    "book_name": validator.validate_book_name,
    "auth": validator.validate_author,
    "category": validator.validate_category,
    "publisher": validator.validate_publisher,
    "publish_time": validator.validate_optional_date,
    "num_storage": lambda value: validator.validate_non_negative_int(value, "Stock quantity"),
}


def _operator_id():
    user = auth_service.current_user
    return user.studentId if user is not None else "system"


def _normalize(field, value):
    text = clean_text(value)
    if field == "num_storage":
        return int(text) if text else 0
    if field == "publish_time":
        return text or None
    return text or None


class BookService:
    def __init__(self):
        self.db = db_manager

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        bid = clean_text(book_id)
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        values = {
            "book_name": book_name,
            "auth": auth,
            "category": category,
            "publisher": publisher,
            "publish_time": publish_time,
            "num_storage": 0 if num_storage in (None, "") else num_storage,
        }
        for field, value in values.items():
            ok, message = FIELD_VALIDATORS[field](value)
            if not ok:
                return False, message
        data = {field: _normalize(field, value) for field, value in values.items()}
        if self.get_book_by_id(bid) is not None:
            return False, "A book with this ID already exists."
        try:
            self.db.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (data["book_name"], bid, data["auth"], data["category"], data["publisher"],
                 data["publish_time"], data["num_storage"], data["num_storage"]),
            )
        except DatabaseError:
            return False, "Failed to add the book because of a database error."
        log_operation("ADD_BOOK", _operator_id(),
                      f"book={bid} title={data['book_name']} stock={data['num_storage']}")
        return True, f"Book '{data['book_name']}' (ID {bid}) added with {data['num_storage']} copies."

    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        try:
            row = fetch_one(self.db.execute_query and _ReadConn(self.db), "SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(row) if row else None

    def get_all_books(self):
        try:
            rows = self.db.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is fuzzy; other fields are exact. Conditions are ANDed."""
        conditions, params = [], []
        title_text = clean_text(title)
        if title_text:
            ok, _ = validator.validate_keyword(title_text)
            if not ok:
                return []
            escaped = title_text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("Publisher", publisher), ("BookId", book_id)):
            text = clean_text(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = self.db.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_book_id(self, book_id):
        return self.search_books(book_id=book_id)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def update_book(self, book_id, **changes):
        bid = clean_text(book_id)
        if not changes:
            return False, "No changes were specified."
        unknown = [key for key in changes if key not in COLUMN_MAP]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}."
        normalized = {}
        for field, value in changes.items():
            ok, message = FIELD_VALIDATORS[field](value)
            if not ok:
                return False, message
            normalized[field] = _normalize(field, value)
        try:
            with self.db.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    return False, "Book not found."
                assignments, params = [], []
                if "num_storage" in normalized:
                    total = normalized["num_storage"]
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if total < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if total < row["NumBookinged"]:
                        return False, f"Stock cannot be lower than the {row['NumBookinged']} pending reservation(s)."
                    assignments.append("NumCanBorrow = ?")
                    params.append(total - on_loan)
                for field, value in normalized.items():
                    assignments.append(f"{COLUMN_MAP[field]} = ?")
                    params.append(value)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        except DatabaseError:
            return False, "Update failed because of a database error. No changes were made."
        log_operation("UPDATE_BOOK", _operator_id(), f"book={bid} fields={','.join(normalized)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. The caller must obtain user confirmation first."""
        bid = clean_text(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with self.db.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                    return False, "Book not found."
                on_loan = int(fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )["c"])
                if on_loan:
                    return False, f"Cannot delete: {on_loan} copy(ies) are currently on loan."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error. No changes were made."
        log_operation("DELETE_BOOK", _operator_id(), f"book={bid} deleted")
        return True, f"Book '{bid}' has been deleted."


class _ReadConn:
    """Adapter so fetch_one can run a read query through the pool-based manager."""

    def __init__(self, manager):
        self._manager = manager

    def execute(self, sql, params=()):
        rows = self._manager.execute_query(sql, params)
        return _ReadCursor(rows)


class _ReadCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


book_service = BookService()
