"""Book catalogue management: CRUD, multi-condition search and stock maintenance."""
from models.book import Book
from services.context import current_actor
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business logic for books. Permission checks are made by the menus."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        ok, error = validator.validate_book_name(book_name)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        ok, error = validator.validate_author(auth)
        if not ok:
            return False, error
        ok, error = validator.validate_category(category)
        if not ok:
            return False, error
        ok, error = validator.validate_publisher(publisher)
        if not ok:
            return False, error
        ok, error = validator.validate_optional_date(publish_time)
        if not ok:
            return False, error
        stock_value = 0 if num_storage in (None, "") else num_storage
        ok, error = validator.validate_non_negative_int(stock_value)
        if not ok:
            return False, error

        stock = int(str(stock_value).strip())
        bid = str(book_id).strip()
        title = str(book_name).strip()
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    title,
                    bid,
                    str(auth).strip(),
                    _clean_optional(category),
                    _clean_optional(publisher),
                    _clean_optional(publish_time),
                    stock,
                    stock,
                ),
            )
        except DatabaseError:
            return False, "Adding the book failed because of a database error."
        log_operation("ADD_BOOK", current_actor(), f"Added book {bid} '{title}' (stock {stock})")
        return True, f"Book '{title}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def _search(self, clauses, params):
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        try:
            rows = db_manager.execute_query(f"SELECT * FROM book{where} ORDER BY BookName, BookId", params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_by_title(self, keyword):
        """Fuzzy title search: every book whose title contains the keyword."""
        text = str(keyword or "").strip()
        if not text:
            return self.get_all_books()
        pattern = f"%{_escape_like(text)}%"
        return self._search(["BookName LIKE ? ESCAPE '\\'"], [pattern])

    def search_by_author(self, author):
        return self._search(["Auth = ?"], [str(author or "").strip()])

    def search_by_category(self, category):
        return self._search(["Category = ?"], [str(category or "").strip()])

    def search_by_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book is not None else []

    def search_by_publisher(self, publisher):
        return self._search(["Publisher = ?"], [str(publisher or "").strip()])

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search: all supplied conditions must match. No conditions returns all books."""
        clauses = []
        params = []
        if _clean_optional(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(str(title).strip())}%")
        if _clean_optional(author):
            clauses.append("Auth = ?")
            params.append(str(author).strip())
        if _clean_optional(category):
            clauses.append("Category = ?")
            params.append(str(category).strip())
        if _clean_optional(book_id):
            clauses.append("BookId = ?")
            params.append(str(book_id).strip())
        if _clean_optional(publisher):
            clauses.append("Publisher = ?")
            params.append(str(publisher).strip())
        return self._search(clauses, params)

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = str(book_id or "").strip()
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error

        updates = {}
        if book_name is not None:
            ok, error = validator.validate_book_name(book_name)
            if not ok:
                return False, error
            updates["BookName"] = str(book_name).strip()
        if auth is not None:
            ok, error = validator.validate_author(auth)
            if not ok:
                return False, error
            updates["Auth"] = str(auth).strip()
        if category is not None:
            ok, error = validator.validate_category(category)
            if not ok:
                return False, error
            updates["Category"] = _clean_optional(category)
        if publisher is not None:
            ok, error = validator.validate_publisher(publisher)
            if not ok:
                return False, error
            updates["Publisher"] = _clean_optional(publisher)
        if publish_time is not None:
            ok, error = validator.validate_optional_date(publish_time)
            if not ok:
                return False, error
            updates["PublishTime"] = _clean_optional(publish_time)
        new_stock = None
        if num_storage is not None:
            ok, error = validator.validate_non_negative_int(num_storage)
            if not ok:
                return False, error
            new_stock = int(str(num_storage).strip())
        if not updates and new_stock is None:
            return False, "No changes were provided."

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                if new_stock is not None:
                    delta = new_stock - int(row["NumStorage"])
                    new_available = int(row["NumCanBorrow"]) + delta
                    if new_available < 0:
                        return False, "Stock cannot be reduced below the number of available copies."
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = new_available
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), bid),
                )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_BOOK", current_actor(), f"Updated book {bid}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. The caller (menu) is responsible for asking the user to confirm."""
        bid = str(book_id or "").strip()
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    return False, "Book not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                if active:
                    return False, f"Cannot delete: {active} copy(ies) are currently on loan."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_BOOK", current_actor(), f"Deleted book {bid}")
        return True, f"Book '{bid}' has been deleted."


book_service = BookService()
