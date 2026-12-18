"""Book catalogue management and inventory helpers."""
from models.book import Book
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

OPTIONAL_FIELDS = {"category", "publisher", "publish_time"}


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def adjust_inventory(conn, book_id, stock_delta=0, available_delta=0, booking_delta=0):
    """Apply inventory changes inside an existing transaction.

    Keeps NumStorage, NumCanBorrow and NumBookinged non-negative and enforces
    NumCanBorrow <= NumStorage. Returns the new (stock, available, booked).
    """
    row = conn.execute(
        "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
        (book_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Book not found.")
    stock = row["NumStorage"] + stock_delta
    available = row["NumCanBorrow"] + available_delta
    booked = row["NumBookinged"] + booking_delta
    if stock < 0 or available < 0 or booked < 0:
        raise BusinessError("Inventory update would produce a negative quantity.")
    if available > stock:
        raise BusinessError("Available quantity cannot exceed stock quantity.")
    conn.execute(
        "UPDATE book SET NumStorage = ?, NumCanBorrow = ?, NumBookinged = ?, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (stock, available, booked, book_id),
    )
    return stock, available, booked


class BookService:
    """CRUD and search operations for books."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        for check in (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ):
            if not check[0]:
                return False, check[1]
        publish_time = _clean_optional(publish_time)
        if publish_time is not None:
            valid, message = validator.validate_date(publish_time)
            if not valid:
                return False, message
        valid, message = validator.validate_non_negative_int(num_storage)
        if not valid:
            return False, message

        book_id = book_id.strip()
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID '{book_id}' already exists."
        stock = int(str(num_storage).strip())
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name.strip(), book_id, auth.strip(), _clean_optional(category),
                 _clean_optional(publisher), publish_time, stock, stock),
            )
        except DatabaseError:
            return False, "Failed to add the book due to a database error."
        log_operation("book_add", None, f"book_id={book_id} title={book_name.strip()} stock={stock}")
        return True, f"Book '{book_name.strip()}' (ID: {book_id}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        if not isinstance(book_id, str) or not book_id.strip():
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE BookId = ?", (book_id.strip(),)
            )
        except DatabaseError as exc:
            log_error("get_book_by_id", str(exc))
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError as exc:
            log_error("get_all_books", str(exc))
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Search with any combination of conditions (all given conditions must match).

        title is a fuzzy (partial) match; the other fields are exact matches.
        """
        conditions, params = [], []
        if title and title.strip():
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title.strip())}%")
        if author and author.strip():
            conditions.append("Auth = ?")
            params.append(author.strip())
        if category and category.strip():
            conditions.append("Category = ?")
            params.append(category.strip())
        if book_id and book_id.strip():
            conditions.append("BookId = ?")
            params.append(book_id.strip())
        if publisher and publisher.strip():
            conditions.append("Publisher = ?")
            params.append(publisher.strip())

        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError as exc:
            log_error("search_books", str(exc))
            return []
        return [Book.from_row(row) for row in rows]

    _VALIDATORS = {
        "book_name": validator.validate_book_name,
        "auth": validator.validate_author,
        "category": validator.validate_category,
        "publisher": validator.validate_publisher,
        "publish_time": validator.validate_date,
        "num_storage": validator.validate_non_negative_int,
    }
    _COLUMNS = {
        "book_name": "BookName",
        "auth": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
    }

    def update_book(self, book_id, **changes):
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        if not changes:
            return False, "No changes were provided."

        cleaned = {}
        for field, value in changes.items():
            if field not in self._VALIDATORS:
                return False, f"Unsupported field: {field}."
            if field in OPTIONAL_FIELDS and _clean_optional(value) is None:
                cleaned[field] = None
                continue
            valid, message = self._VALIDATORS[field](str(value) if field == "num_storage" else value)
            if not valid:
                return False, message
            cleaned[field] = value

        try:
            with db_manager.transaction() as conn:
                columns, params = [], []
                for field, value in cleaned.items():
                    if field == "num_storage":
                        continue
                    columns.append(f"{self._COLUMNS[field]} = ?")
                    params.append(_clean_optional(value) if field in OPTIONAL_FIELDS else str(value).strip())
                if "num_storage" in cleaned:
                    new_stock = int(str(cleaned["num_storage"]).strip())
                    delta = new_stock - book.num_storage
                    adjust_inventory(conn, book.book_id, stock_delta=delta, available_delta=delta)
                if columns:
                    conn.execute(
                        f"UPDATE book SET {', '.join(columns)}, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ?",
                        tuple(params + [book.book_id]),
                    )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("book_update", None, f"book_id={book.book_id} fields={','.join(changes)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                count = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book.book_id,)
                ).fetchone()["c"]
                if count:
                    raise BusinessError("This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (book.book_id,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("book_delete", None, f"book_id={book.book_id}")
        return True, f"Book '{book.book_name}' (ID: {book.book_id}) has been deleted."


book_service = BookService()
