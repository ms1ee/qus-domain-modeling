"""Book management service: CRUD, search and inventory maintenance."""
from models.entities import Book
from utils.database import db_manager, exec_stmt, fetch_rows
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_operation
from utils.validators import validator


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _count(conn, sql, params=()):
    rows = fetch_rows(conn, sql, params)
    return int(rows[0]["cnt"] or 0) if rows else 0


def _opt(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _delete_book_op(conn, book_id):
    if not fetch_rows(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)):
        raise BusinessError("Book not found.")
    if _count(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)):
        raise BusinessError("This book has active loans and cannot be deleted.")
    if _count(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0", (book_id,)):
        raise BusinessError("This book has pending reservations and cannot be deleted.")
    exec_stmt(conn, "DELETE FROM user_book WHERE BookId = ?", (book_id,))
    exec_stmt(conn, "DELETE FROM book WHERE BookId = ?", (book_id,))


def _update_book_op(conn, book_id, updates, new_storage):
    rows = fetch_rows(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
    if not rows:
        raise BusinessError("Book not found.")
    row = rows[0]
    if new_storage is not None:
        delta = new_storage - int(row["NumStorage"] or 0)
        new_available = int(row["NumCanBorrow"] or 0) + delta
        if new_available < 0:
            raise BusinessError("Stock cannot be reduced below the number of copies currently on loan.")
        updates["NumStorage"] = new_storage
        updates["NumCanBorrow"] = new_available
    if not updates:
        return False
    assignments = [f"{column} = ?" for column in updates]
    params = list(updates.values())
    assignments.append("UpdateTime = CURRENT_TIMESTAMP")
    params.append(book_id)
    exec_stmt(conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
    return True


class BookService:
    """Business operations for books."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 information items. Returns (bool success, str message)."""
        stock_input = "0" if num_storage in (None, "") else str(num_storage).strip()
        for ok, message in (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_publish_time(publish_time),
            validator.validate_stock(stock_input),
        ):
            if not ok:
                return False, message
        bid = str(book_id).strip()
        stock = int(stock_input)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "A book with this ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    str(book_name).strip(),
                    bid,
                    str(auth).strip(),
                    _opt(category),
                    _opt(publisher),
                    _opt(publish_time),
                    stock,
                    stock,
                ),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("add_book", "admin", f"book={bid} stock={stock}")
        return True, f"Book '{str(book_name).strip()}' (ID {bid}) added successfully with stock {stock}."

    def get_book_by_id(self, book_id):
        """Return a Book or None."""
        if book_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        """Return all books ordered by title."""
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact. Conditions combine with AND."""
        clauses, params = [], []
        if _opt(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_opt(title))}%")
        if _opt(author):
            clauses.append("Auth = ?")
            params.append(_opt(author))
        if _opt(category):
            clauses.append("Category = ?")
            params.append(_opt(category))
        if _opt(book_id):
            clauses.append("BookId = ?")
            params.append(_opt(book_id))
        if _opt(publisher):
            clauses.append("Publisher = ?")
            params.append(_opt(publisher))
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, book_name=None, author=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update provided fields only (None means unchanged). Returns (bool, message)."""
        bid = str(book_id).strip() if book_id is not None else ""
        if not bid:
            return False, "Book ID cannot be empty."
        updates = {}
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
            updates["BookName"] = str(book_name).strip()
        if author is not None:
            checks.append(validator.validate_author(author))
            updates["Auth"] = str(author).strip()
        if category is not None:
            checks.append(validator.validate_category(category))
            updates["Category"] = _opt(category)
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
            updates["Publisher"] = _opt(publisher)
        if publish_time is not None:
            checks.append(validator.validate_publish_time(publish_time))
            updates["PublishTime"] = _opt(publish_time)
        new_storage = None
        if num_storage is not None:
            checks.append(validator.validate_stock(num_storage))
            new_storage = int(str(num_storage).strip())
        for ok, message in checks:
            if not ok:
                return False, message
        try:
            changed = db_manager.run_in_transaction(_update_book_op, bid, updates, new_storage)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        if not changed:
            return False, "No changes were provided."
        log_operation("update_book", "admin", f"book={bid} updated")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book (no prompt; the menu confirms). Returns (bool, message)."""
        bid = str(book_id).strip() if book_id is not None else ""
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            db_manager.run_in_transaction(_delete_book_op, bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("delete_book", "admin", f"book={bid} deleted")
        return True, f"Book {bid} has been deleted."


book_service = BookService()
