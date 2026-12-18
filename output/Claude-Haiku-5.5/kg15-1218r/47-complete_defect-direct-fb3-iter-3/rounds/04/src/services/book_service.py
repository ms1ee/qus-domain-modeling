"""Book catalogue services: CRUD operations and multi-condition search."""
from services.auth_service import auth_service
from services.inventory import count_active_loans
from utils.database import DatabaseError, TransactionRejected, db_manager
from utils.logger import log_operation
from utils.validators import first_error, validator

DB_ERROR = "The operation could not be completed due to a database error. No changes were made."

UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
}
OPTIONAL_FIELDS = {"category", "publisher", "publish_time"}


def _to_int(value):
    if value is None or str(value).strip() == "":
        return 0
    return int(str(value).strip())


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _like_escape(keyword):
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """CRUD and search operations on books."""

    def get_book_by_id(self, book_id):
        """Return the unique book record (dict) for book_id, or None."""
        if not book_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 information items. Returns (bool, message)."""
        stock_input = 0 if num_storage in (None, "") else num_storage
        error = first_error(
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(stock_input, "Stock quantity"),
        )
        if error:
            return False, error
        bid = str(book_id).strip()
        title = str(book_name).strip()
        stock = _to_int(stock_input)
        try:
            if self.get_book_by_id(bid):
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (title, bid, str(auth).strip(), _clean_optional(category), _clean_optional(publisher),
                 _clean_optional(publish_time), stock, stock),
            )
        except DatabaseError:
            return False, DB_ERROR
        log_operation("BOOK_ADD", auth_service.operator_id(), f"Added book {bid} '{title}' stock={stock}")
        return True, f"Book '{title}' (ID: {bid}) was added with {stock} copy(ies)."

    def update_book(self, book_id, **fields):
        """Update book fields. Allowed keys: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = str(book_id).strip()
        allowed = set(UPDATABLE_COLUMNS) | {"num_storage"}
        unknown = set(fields) - allowed
        if unknown:
            return False, f"Unknown field(s): {', '.join(sorted(unknown))}."
        if not fields:
            return False, "No changes were specified."
        checks = {
            "book_name": validator.validate_book_title,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_optional_date,
            "num_storage": lambda v: validator.validate_non_negative_int(v, "Stock quantity"),
        }
        for field, value in fields.items():
            ok, message = checks[field](value)
            if not ok:
                return False, message
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise TransactionRejected(f"Book '{bid}' was not found.")
                book = rows[0]
                assignments, params = [], []
                for field, value in fields.items():
                    if field == "num_storage":
                        new_stock = _to_int(value)
                        new_available = int(book["NumCanBorrow"] or 0) + (new_stock - int(book["NumStorage"] or 0))
                        if new_available < 0:
                            raise TransactionRejected(
                                "Stock cannot be lower than the number of copies currently on loan."
                            )
                        assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                        params += [new_stock, new_available]
                    else:
                        assignments.append(f"{UPDATABLE_COLUMNS[field]} = ?")
                        params.append(_clean_optional(value) if field in OPTIONAL_FIELDS else str(value).strip())
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                db_manager.update_on(
                    conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params)
                )
        except TransactionRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR
        log_operation("BOOK_UPDATE", auth_service.operator_id(), f"Updated book {bid}: {', '.join(fields)}")
        return True, f"Book '{bid}' was updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Blocked while copies are on loan or reservations are pending."""
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise TransactionRejected(f"Book '{bid}' was not found.")
                title = rows[0]["BookName"]
                loans = count_active_loans(conn, bid)
                if loans:
                    raise TransactionRejected(f"Cannot delete: {loans} copy(ies) are currently on loan.")
                pending = db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0 AND ReturnTime IS NULL",
                    (bid,),
                )[0]["cnt"]
                if pending:
                    raise TransactionRejected(f"Cannot delete: {pending} reservation(s) are pending.")
                db_manager.update_on(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except TransactionRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR
        log_operation("BOOK_DELETE", auth_service.operator_id(), f"Deleted book {bid} '{title}'")
        return True, f"Book '{title}' (ID: {bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; the other fields are exact matches.

        Conditions left as None or empty are ignored. With no conditions, all books are returned.
        """
        conditions, params = [], []
        if title and str(title).strip():
            conditions.append(r"BookName LIKE ? ESCAPE '\'")
            params.append(f"%{_like_escape(str(title).strip())}%")
        if author and str(author).strip():
            conditions.append("Auth = ?")
            params.append(str(author).strip())
        if category and str(category).strip():
            conditions.append("Category = ?")
            params.append(str(category).strip())
        if book_id and str(book_id).strip():
            conditions.append("BookId = ?")
            params.append(str(book_id).strip())
        if publisher and str(publisher).strip():
            conditions.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []


book_service = BookService()
