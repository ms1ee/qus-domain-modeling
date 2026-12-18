"""Book information service: CRUD operations and multi-condition search."""

from models.book import Book
from services.errors import BusinessRuleError
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import parse_non_negative_int, validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _operator():
    from services.auth_service import auth_service  # lazy import avoids cycles

    user = auth_service.current_user
    return user.student_id if user else "system"


class BookService:
    def get_book_by_id(self, book_id):
        key = _clean(book_id)
        if not key:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (key,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy (partial) match; other fields are exact matches."""
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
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
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a new book. Returns (success, message)."""
        for ok, err in (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
        ):
            if not ok:
                return False, err
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()
        ok, err = validator.validate_stock(stock_text)
        if not ok:
            return False, err
        stock = parse_non_negative_int(stock_text)
        key = str(book_id).strip()
        if self.get_book_by_id(key) is not None:
            return False, f"Book ID '{key}' already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    str(book_name).strip(),
                    key,
                    str(auth).strip(),
                    _clean(category),
                    _clean(publisher),
                    _clean(publish_time),
                    stock,
                    stock,
                ),
            )
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("BOOK_ADD", _operator(), f"book={key} title='{str(book_name).strip()}' stock={stock}")
        return True, f"Book '{str(book_name).strip()}' (ID: {key}) added successfully with {stock} copies."

    def update_book(self, book_id, **fields):
        """Update book fields. Allowed keys: book_name, auth, category, publisher, publish_time, num_storage.

        Returns (success, message). Changing num_storage adjusts available copies accordingly.
        """
        key = _clean(book_id)
        if self.get_book_by_id(key) is None:
            return False, "Book not found."
        assignments, params = [], []
        new_storage = None

        def add_text(field, column, check):
            value = fields.get(field)
            if value is None or str(value).strip() == "":
                return None
            ok, err = check(value)
            if not ok:
                raise ValueError(err)
            assignments.append(f"{column} = ?")
            params.append(_clean(value) if field != "book_name" else str(value).strip())
            return True

        try:
            add_text("book_name", "BookName", validator.validate_book_name)
            add_text("auth", "Auth", validator.validate_author)
            add_text("category", "Category", validator.validate_category)
            add_text("publisher", "Publisher", validator.validate_publisher)
            add_text("publish_time", "PublishTime", validator.validate_optional_date)
        except ValueError as exc:
            return False, str(exc)

        if fields.get("num_storage") not in (None, ""):
            ok, err = validator.validate_stock(fields["num_storage"])
            if not ok:
                return False, err
            new_storage = parse_non_negative_int(fields["num_storage"])

        if not assignments and new_storage is None:
            return False, "No changes were provided."

        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(
                    conn, "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (key,)
                )
                if not rows:
                    raise BusinessRuleError("Book not found.")
                current = rows[0]
                if new_storage is not None:
                    if new_storage < int(current["NumBookinged"]):
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the current number of reservations ({current['NumBookinged']})."
                        )
                    on_loan = int(current["NumStorage"]) - int(current["NumCanBorrow"])
                    new_available = new_storage - on_loan
                    if new_available < 0:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the number of copies on loan ({on_loan})."
                        )
                    assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([new_storage, new_available])
                params.append(key)
                db_manager.update_on(
                    conn,
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(params),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("BOOK_UPDATE", _operator(), f"book={key} fields={sorted(fields.keys())}")
        return True, f"Book {key} updated successfully."

    def delete_book(self, book_id):
        """Delete a book with no active loans or reservations. Returns (success, message)."""
        key = _clean(book_id)
        book = self.get_book_by_id(key)
        if book is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                active = db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (key,),
                )
                if int(active[0]["cnt"]) > 0:
                    raise BusinessRuleError(
                        "This book has active loans or reservations and cannot be deleted yet."
                    )
                db_manager.update_on(conn, "DELETE FROM user_book WHERE BookId = ?", (key,))
                db_manager.update_on(conn, "DELETE FROM book WHERE BookId = ?", (key,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("BOOK_DELETE", _operator(), f"book={key} title='{book.book_name}'")
        return True, f"Book '{book.book_name}' (ID: {key}) has been deleted."


book_service = BookService()
