"""Book information management: CRUD, search and inventory fields."""
import sqlite3

from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import db_manager, query_in, update_in
from utils.logger import log_error, log_operation
from utils.validators import validator


class BookService:
    """CRUD and search operations on the book table."""

    @staticmethod
    def _clean(value):
        if value is None:
            return None
        text = str(value).strip()
        return text if text else None

    @staticmethod
    def _validate(book_name, book_id, auth, category, publisher, publish_time, num_storage):
        checks = (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(num_storage),
        )
        for valid, message in checks:
            if not valid:
                return False, message
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 fields. Returns (bool success, str message)."""
        if num_storage is None or (isinstance(num_storage, str) and not num_storage.strip()):
            num_storage = 0
        valid, error = self._validate(book_name, book_id, auth, category, publisher,
                                      publish_time, num_storage)
        if not valid:
            return False, error
        bid = str(book_id).strip()
        title = str(book_name).strip()
        storage = int(str(num_storage).strip())
        try:
            with db_manager.transaction() as conn:
                if query_in(conn, "SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessRuleError(f"A book with ID '{bid}' already exists.")
                update_in(conn,
                          "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                          "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                          (title, bid, str(auth).strip(), self._clean(category), self._clean(publisher),
                           self._clean(publish_time), storage, storage))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("add_book", str(exc))
            return False, "Adding the book failed due to a database error."
        log_operation("add_book", auth_service.current_actor_id(), f"added book {bid} '{title}'")
        return True, f"Book '{title}' (ID: {bid}) added successfully."

    def get_book_by_id(self, book_id):
        if book_id is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_by_title(self, keyword):
        """Fuzzy match: all books whose title contains the keyword."""
        return db_manager.execute_query(
            "SELECT * FROM book WHERE BookName LIKE ? ORDER BY BookName", (f"%{str(keyword).strip()}%",))

    def search_by_author(self, author):
        return db_manager.execute_query("SELECT * FROM book WHERE Auth = ? ORDER BY BookName",
                                        (str(author).strip(),))

    def search_by_category(self, category):
        return db_manager.execute_query("SELECT * FROM book WHERE Category = ? ORDER BY BookName",
                                        (str(category).strip(),))

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher):
        return db_manager.execute_query("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName",
                                        (str(publisher).strip(),))

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged. Stock changes keep inventory counters consistent."""
        bid = str(book_id).strip()
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_optional_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
        for valid, message in checks:
            if not valid:
                return False, message
        try:
            with db_manager.transaction() as conn:
                rows = query_in(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError("Book not found.")
                book = rows[0]
                assignments, params = [], []
                if book_name is not None:
                    assignments.append("BookName = ?")
                    params.append(str(book_name).strip())
                if auth is not None:
                    assignments.append("Auth = ?")
                    params.append(str(auth).strip())
                if category is not None:
                    assignments.append("Category = ?")
                    params.append(self._clean(category))
                if publisher is not None:
                    assignments.append("Publisher = ?")
                    params.append(self._clean(publisher))
                if publish_time is not None:
                    assignments.append("PublishTime = ?")
                    params.append(self._clean(publish_time))
                if num_storage is not None:
                    new_storage = int(str(num_storage).strip())
                    loaned = book["NumStorage"] - book["NumCanBorrow"]
                    if new_storage < loaned:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {loaned} copies currently on loan.")
                    if book["NumBookinged"] > new_storage:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {book['NumBookinged']} pending reservations.")
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_storage, new_storage - loaned]
                if not assignments:
                    raise BusinessRuleError("No changes were provided.")
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                update_in(conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        log_operation("update_book", auth_service.current_actor_id(), f"updated book {bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, str)."""
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                if not query_in(conn, "SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessRuleError("Book not found.")
                records = query_in(conn, "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ?",
                                   (bid,))[0]["total"]
                if records:
                    raise BusinessRuleError("This book has circulation records and cannot be deleted.")
                update_in(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_book", auth_service.current_actor_id(), f"deleted book {bid}")
        return True, f"Book '{bid}' deleted successfully."


book_service = BookService()
