"""Book catalogue management: CRUD, multi-condition search and inventory fields."""
from models.book import Book
from services.auth_service import current_actor
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_non_negative_int(0 if num_storage in (None, "") else num_storage),
        ]
        if publish_time not in (None, ""):
            checks.append(validator.validate_date(publish_time))
        for ok, error in checks:
            if not ok:
                return False, error
        bid = str(book_id).strip()
        name = str(book_name).strip()
        author = str(auth).strip()
        stock = 0 if num_storage in (None, "") else int(str(num_storage).strip())
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, _clean_optional(category), _clean_optional(publisher),
                 _clean_optional(publish_time), stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", current_actor(), f"book={bid} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return a Book or None."""
        bid = _clean_optional(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search; supplied conditions are combined with AND.

        title is a fuzzy (contains) match; the other fields are exact matches.
        """
        conditions, params = [], []
        if _clean_optional(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(str(title).strip())}%")
        if _clean_optional(author):
            conditions.append("Auth = ?")
            params.append(str(author).strip())
        if _clean_optional(category):
            conditions.append("Category = ?")
            params.append(str(category).strip())
        if _clean_optional(book_id):
            conditions.append("BookId = ?")
            params.append(str(book_id).strip())
        if _clean_optional(publisher):
            conditions.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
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

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update selected fields (None = unchanged; '' clears an optional field).

        num_storage is the total number of copies; copies on loan are kept and the
        shelf stock is recalculated from them.
        """
        bid = _clean_optional(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time not in (None, ""):
            checks.append(validator.validate_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
        for ok, error in checks:
            if not ok:
                return False, error

        assignments, params = [], []
        if book_name is not None:
            assignments.append("BookName = ?")
            params.append(str(book_name).strip())
        if auth is not None:
            assignments.append("Auth = ?")
            params.append(str(auth).strip())
        if category is not None:
            assignments.append("Category = ?")
            params.append(_clean_optional(category))
        if publisher is not None:
            assignments.append("Publisher = ?")
            params.append(_clean_optional(publisher))
        if publish_time is not None:
            assignments.append("PublishTime = ?")
            params.append(_clean_optional(publish_time))
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,)).fetchone()
                if row is None:
                    return False, f"Book '{bid}' not found."
                if num_storage is not None:
                    new_total = int(str(num_storage).strip())
                    on_loan = conn.execute(
                        "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                        (bid,)).fetchone()["cnt"]
                    if new_total < on_loan:
                        return False, f"Total stock cannot be less than the {on_loan} copies currently on loan."
                    if new_total < row["NumBookinged"]:
                        return False, (f"Total stock cannot be less than the {row['NumBookinged']} "
                                       "pending reservations.")
                    shelf = new_total - on_loan
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [shelf, shelf]
                if not assignments:
                    return False, "No changes were specified."
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                             tuple(params + [bid]))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", current_actor(), f"updated book {bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book and its history. Refused while loans or reservations are active."""
        bid = _clean_optional(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, f"Book '{bid}' not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (bid,)).fetchone()["cnt"]
                if active:
                    return False, (f"Cannot delete: {active} active loan(s) or reservation(s) exist. "
                                   "Process returns or cancel reservations first.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
                name = row["BookName"]
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", current_actor(), f"deleted book {bid}")
        return True, f"Book '{name}' (ID: {bid}) has been deleted."


book_service = BookService()
