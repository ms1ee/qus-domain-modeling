"""Book information management: CRUD, multi-condition search and inventory checks."""

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import DB_ERROR_MESSAGE, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)


def _optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business logic for books and inventory. Permission checks are done by the menus."""

    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookId")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a new book. Duplicate IDs are rejected. Returns (bool, str)."""
        checks = (
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_publish_time(publish_time),
            validator.validate_non_negative_int(0 if num_storage is None else num_storage),
        )
        for ok, message in checks:
            if not ok:
                return False, message
        bid = str(book_id).strip()
        name = str(book_name).strip()
        stock = int(str(0 if num_storage is None else num_storage).strip())
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Duplicate IDs are not allowed; use update instead."
        rows = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, str(auth).strip(), _optional(category), _optional(publisher),
             _optional(publish_time), stock, stock),
        )
        if rows != 1:
            return False, DB_ERROR_MESSAGE
        log_operation("ADD_BOOK", auth_service.actor_id(), f"book={bid} title='{name}' stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a field; empty string clears optional fields."""
        bid = str(book_id or "").strip()
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_title(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_publish_time(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
        for ok, message in checks:
            if not ok:
                return False, message

        assignments, params = [], []
        if book_name is not None:
            assignments.append("BookName = ?")
            params.append(str(book_name).strip())
        if auth is not None:
            assignments.append("Auth = ?")
            params.append(str(auth).strip())
        if category is not None:
            assignments.append("Category = ?")
            params.append(_optional(category))
        if publisher is not None:
            assignments.append("Publisher = ?")
            params.append(_optional(publisher))
        if publish_time is not None:
            assignments.append("PublishTime = ?")
            params.append(_optional(publish_time))
        new_stock = None
        if num_storage is not None:
            new_stock = int(str(num_storage).strip())
        if not assignments and new_stock is None:
            return False, "No changes were specified."

        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(
                    conn,
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                )
                if not rows:
                    return False, "Book not found."
                current = rows[0]
                if new_stock is not None:
                    on_loan = int(current["NumStorage"]) - int(current["NumCanBorrow"])
                    new_available = new_stock - on_loan
                    if new_available < 0:
                        return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                    if int(current["NumBookinged"]) > new_stock:
                        return False, (f"Stock cannot be lower than the {current['NumBookinged']} "
                                       "pending reservations.")
                    assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([new_stock, new_available])
                db_manager.tx_update(
                    conn,
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    params + [bid],
                )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("UPDATE_BOOK", auth_service.actor_id(), f"book={bid} updated")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no active loans or reservations. Returns (bool, str)."""
        bid = str(book_id or "").strip()
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                active = db_manager.tx_query(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                )
                if int(active[0]["cnt"]) > 0:
                    return False, "This book has active loans or reservations and cannot be deleted."
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.tx_update(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("DELETE_BOOK", auth_service.actor_id(), f"book={bid} deleted")
        return True, f"Book '{bid}' has been deleted."

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is fuzzy; other fields are exact. Conditions are ANDed."""
        conditions, params = [], []
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(str(title).strip())}%")
        if author:
            conditions.append("Auth = ?")
            params.append(str(author).strip())
        if category:
            conditions.append("Category = ?")
            params.append(str(category).strip())
        if publisher:
            conditions.append("Publisher = ?")
            params.append(str(publisher).strip())
        if book_id:
            conditions.append("BookId = ?")
            params.append(str(book_id).strip())
        if not conditions:
            return []
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE {' AND '.join(conditions)} ORDER BY BookName, BookId",
            params,
        )

    def search_by_title(self, keyword):
        """Fuzzy title search: returns all books whose title contains the keyword."""
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        """Exact author search."""
        return self.search_books(author=author)

    def search_by_category(self, category):
        """Books in the specified category."""
        return self.search_books(category=category)

    def search_by_book_id(self, book_id):
        """Exact book ID search (returns at most one book)."""
        return self.search_books(book_id=book_id)

    def search_by_publisher(self, publisher):
        """Books from the specified publisher."""
        return self.search_books(publisher=publisher)

    def get_insufficient_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookId",
            (threshold,),
        )


book_service = BookService()
