"""Book catalogue management: CRUD, multi-condition search, inventory and statistics."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DatabaseError, db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _operator_id():
    user = auth_service.current_user
    return user.studentId if user else "system"


class BookService:
    """Manages book records and their inventory counters."""

    def _fail(self, operation, exc):
        log_error(operation, str(exc))
        return False, DB_ERROR_MSG

    @staticmethod
    def _check_fields(book_name=None, book_id=None, auth=None, category=None,
                      publisher=None, publish_time=None):
        checks = []
        if book_id is not None:
            checks.append(validator.validate_book_id(book_id))
        if book_name is not None:
            checks.append(validator.validate_text(book_name, "Book title", 1, 30))
        if auth is not None:
            checks.append(validator.validate_text(auth, "Author", 1, 20))
        if category is not None:
            checks.append(validator.validate_optional_text(category, "Category", 10))
        if publisher is not None:
            checks.append(validator.validate_optional_text(publisher, "Publisher", 30))
        if publish_time is not None:
            checks.append(validator.validate_optional_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg
        return True, ""

    # ----- queries -----------------------------------------------------------
    def get_book_by_id(self, book_id):
        bid = validator.clean(book_id)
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

    def _scalar(self, sql):
        try:
            rows = db_manager.execute_query(sql)
        except DatabaseError:
            return 0
        return int(rows[0]["c"] or 0) if rows else 0

    def count_books(self):
        return self._scalar("SELECT COUNT(*) AS c FROM book")

    def total_copies(self):
        return self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book")

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a partial match; other fields are exact.

        Conditions are combined with AND. With no conditions, all books are returned.
        """
        conditions, params = [], []
        if validator.clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(validator.clean(title))}%")
        if validator.clean(author):
            conditions.append("Auth = ?")
            params.append(validator.clean(author))
        if validator.clean(category):
            conditions.append("Category = ?")
            params.append(validator.clean(category))
        if validator.clean(publisher):
            conditions.append("Publisher = ?")
            params.append(validator.clean(publisher))
        if validator.clean(book_id):
            conditions.append("BookId = ?")
            params.append(validator.clean(book_id))
        sql = "SELECT * FROM book"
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

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def search_by_id(self, book_id):
        return self.search_books(book_id=book_id)

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Circulation count per book, sorted from most to least circulated."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS Frequency "
                "FROM book b LEFT JOIN user_book u ON b.BookId = u.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
            )
        except DatabaseError:
            return []

    # ----- commands ----------------------------------------------------------
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        ok, msg = self._check_fields(book_name=book_name, book_id=book_id, auth=auth,
                                     category=category, publisher=publisher,
                                     publish_time=publish_time)
        if not ok:
            return False, msg
        stock = 0 if num_storage in (None, "") else validator.parse_non_negative_int(num_storage)
        if stock is None:
            return False, "Stock quantity must be a non-negative integer."
        bid = validator.clean(book_id)
        name = validator.clean(book_name)
        author = validator.clean(auth)
        category_value = validator.clean(category) or None
        publisher_value = validator.clean(publisher) or None
        publish_value = validator.clean(publish_time) or None
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is not None:
                    raise BusinessRuleError(f"Book ID '{bid}' already exists.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, category_value, publisher_value, publish_value, stock, stock),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("ADD_BOOK", exc)
        log_operation("ADD_BOOK", _operator_id(), f"book={bid} copies={stock}")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a value; '' clears an optional field.

        Changing the stock quantity keeps the available count consistent:
        the number of copies currently on loan is preserved.
        """
        bid = validator.clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        ok, msg = self._check_fields(book_name=book_name, auth=auth, category=category,
                                     publisher=publisher, publish_time=publish_time)
        if not ok:
            return False, msg
        values = {}
        if book_name is not None:
            values["BookName"] = validator.clean(book_name)
        if auth is not None:
            values["Auth"] = validator.clean(auth)
        if category is not None:
            values["Category"] = validator.clean(category) or None
        if publisher is not None:
            values["Publisher"] = validator.clean(publisher) or None
        if publish_time is not None:
            values["PublishTime"] = validator.clean(publish_time) or None
        new_stock = None
        if num_storage is not None:
            new_stock = validator.parse_non_negative_int(num_storage)
            if new_stock is None:
                return False, "Stock quantity must be a non-negative integer."
        if not values and new_stock is None:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                current = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if current is None:
                    raise BusinessRuleError("Book not found.")
                if new_stock is not None:
                    if new_stock < current["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {current['NumBookinged']} active reservation(s)."
                        )
                    on_loan = current["NumStorage"] - current["NumCanBorrow"]
                    if new_stock < on_loan:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                        )
                    values["NumStorage"] = new_stock
                    values["NumCanBorrow"] = new_stock - on_loan
                assignments = [f"{column} = ?" for column in values]
                # Column names are fixed literals; values are bound parameters.
                conn.execute(
                    "UPDATE book SET " + ", ".join(assignments) + ", UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*values.values(), bid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("UPDATE_BOOK", exc)
        log_operation("UPDATE_BOOK", _operator_id(), f"book={bid}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        bid = validator.clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                )["c"]
                if active:
                    raise BusinessRuleError("This book has active loans or reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("DELETE_BOOK", exc)
        log_operation("DELETE_BOOK", _operator_id(), f"book={bid}")
        return True, f"Book '{book.bookName}' ({bid}) and its circulation history were deleted."


book_service = BookService()
