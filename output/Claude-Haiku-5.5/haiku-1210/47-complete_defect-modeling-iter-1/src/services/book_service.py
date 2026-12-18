"""Book management: CRUD, multi-condition search, stock rules and status queries."""
from models.book import Book
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _like_pattern(keyword):
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _first_error(results):
    for ok, message in results:
        if not ok:
            return message
    return None


def _validate_book_fields(book_name, book_id, author, category, publisher, publish_time):
    return _first_error((
        validator.validate_book_name(book_name),
        validator.validate_book_id(book_id),
        validator.validate_author(author),
        validator.validate_category(category),
        validator.validate_publisher(publisher),
        validator.validate_optional_date(publish_time),
    ))


class BookService:
    """Performs book operations. Permission checks are done by the menus."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        if num_storage is None or str(num_storage).strip() == "":
            num_storage = 0
        error = _validate_book_fields(book_name, book_id, auth, category, publisher, publish_time)
        if error:
            return False, error
        ok, message = validator.validate_non_negative_int(num_storage)
        if not ok:
            return False, message
        stock = int(str(num_storage).strip())
        try:
            if self.get_book_by_id(book_id) is not None:
                return False, f"Book ID '{book_id}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError:
            return False, "Failed to add the book. Please try again later."
        log_operation("add_book", book_id, f"title={book_name}; stock={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        book_id = _clean(book_id)
        if book_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return self.search_books()

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Criteria combine with AND; no criteria returns all books."""
        conditions = []
        params = []
        title = _clean(title)
        author = _clean(author)
        category = _clean(category)
        book_id = _clean(book_id)
        publisher = _clean(publisher)
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(_like_pattern(title))
        if author:
            conditions.append("Auth = ?")
            params.append(author)
        if category:
            conditions.append("Category = ?")
            params.append(category)
        if book_id:
            conditions.append("BookId = ?")
            params.append(book_id)
        if publisher:
            conditions.append("Publisher = ?")
            params.append(publisher)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update the given fields; None means unchanged. Stock changes keep inventory rules."""
        book_id = _clean(book_id)
        if book_id is None:
            return False, "Book ID cannot be empty."
        updates = {}
        checks = []
        if book_name is not None:
            value = _clean(book_name)
            checks.append(validator.validate_book_name(value))
            updates["BookName"] = value
        if auth is not None:
            value = _clean(auth)
            checks.append(validator.validate_author(value))
            updates["Auth"] = value
        if category is not None:
            value = _clean(category)
            checks.append(validator.validate_category(value))
            updates["Category"] = value
        if publisher is not None:
            value = _clean(publisher)
            checks.append(validator.validate_publisher(value))
            updates["Publisher"] = value
        if publish_time is not None:
            value = _clean(publish_time)
            checks.append(validator.validate_optional_date(value))
            updates["PublishTime"] = value
        if num_storage is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
        error = _first_error(checks)
        if error:
            return False, error
        new_total = int(str(num_storage).strip()) if num_storage is not None else None
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(
                    conn,
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,),
                )
                if not rows:
                    return False, "Book not found."
                current = rows[0]
                if new_total is not None:
                    on_loan = int(current["NumStorage"]) - int(current["NumCanBorrow"])
                    if new_total < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if new_total < int(current["NumBookinged"]):
                        return False, (
                            f"Stock cannot be lower than the {current['NumBookinged']} pending reservation(s)."
                        )
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_total - on_loan
                if not updates:
                    return False, "No changes were provided."
                assignments = [f"{column} = ?" for column in updates]
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params = list(updates.values()) + [book_id]
                db_manager.update_on(
                    conn,
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    tuple(params),
                )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("update_book", book_id, f"fields={', '.join(updates)}")
        return True, f"Book '{book_id}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book. The menu asks for confirmation before calling this."""
        book_id = _clean(book_id)
        if book_id is None:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    return False, "Book not found."
                name = rows[0]["BookName"]
                active = db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (book_id,),
                )
                pending = int(active[0]["cnt"])
                if pending:
                    return False, f"Cannot delete: {pending} active loan(s) or reservation(s) exist for this book."
                db_manager.update_on(conn, "DELETE FROM user_book WHERE BookId = ?", (book_id,))
                db_manager.update_on(conn, "DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("delete_book", book_id, f"title={name}")
        return True, f"Book '{name}' (ID: {book_id}) has been deleted."

    def get_book_status(self, book_id):
        """Return book details with active loans and the reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
                (book.book_id,),
            )
            queue = db_manager.execute_query(
                "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
                (book.book_id,),
            )
        except DatabaseError:
            return None
        return {"book": book, "active_loans": loans, "reservation_queue": queue}


book_service = BookService()
