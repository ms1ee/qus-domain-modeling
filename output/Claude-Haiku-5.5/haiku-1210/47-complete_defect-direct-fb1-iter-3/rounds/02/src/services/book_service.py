"""Book catalogue management: CRUD, inventory maintenance and search."""
from services.circulation_utils import current_actor
from utils.database import DatabaseError, db_manager
from utils.errors import BusinessError
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _clean(value):
    return "" if value is None else str(value).strip()


def _check(result):
    ok, err = result
    if not ok:
        raise BusinessError(err)


class BookService:
    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        try:
            _check(validator.validate_book_title(book_name))
            _check(validator.validate_book_id(book_id))
            _check(validator.validate_author(auth))
            _check(validator.validate_category(category))
            _check(validator.validate_publisher(publisher))
            _check(validator.validate_publish_time(publish_time))
            _check(validator.validate_stock(num_storage))
        except BusinessError as exc:
            return False, str(exc)

        bid = _clean(book_id)
        stock = int(num_storage) if not isinstance(num_storage, str) else int(_clean(num_storage))
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        ptime = _clean(publish_time) or None
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone():
                    raise BusinessError(f"Book ID '{bid}' already exists.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (_clean(book_name), bid, _clean(auth), cat, pub, ptime, stock, stock),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Failed to add the book due to a database error."
        log_operation("BOOK_ADD", current_actor(), f"Added book {bid} '{_clean(book_name)}' stock={stock}")
        return True, f"Book '{_clean(book_name)}' ({bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        rows = self._query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (_clean(book_id),))
        return rows[0] if rows else None

    def get_all_books(self):
        return self._query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName")

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a field; an empty string clears an optional field.

        num_storage is the total number of copies owned by the library.
        """
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                updates = {}
                if book_name is not None:
                    _check(validator.validate_book_title(book_name))
                    updates["BookName"] = _clean(book_name)
                if auth is not None:
                    _check(validator.validate_author(auth))
                    updates["Auth"] = _clean(auth)
                if category is not None:
                    _check(validator.validate_category(category))
                    updates["Category"] = _clean(category) or None
                if publisher is not None:
                    _check(validator.validate_publisher(publisher))
                    updates["Publisher"] = _clean(publisher) or None
                if publish_time is not None:
                    _check(validator.validate_publish_time(publish_time))
                    updates["PublishTime"] = _clean(publish_time) or None
                if num_storage is not None:
                    _check(validator.validate_stock(num_storage))
                    new_total = int(_clean(num_storage))
                    on_loan = conn.execute(
                        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                    ).fetchone()["c"]
                    if new_total < on_loan:
                        raise BusinessError(
                            f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                        )
                    if row["NumBookinged"] > new_total:
                        raise BusinessError("Stock cannot be lower than the number of queued reservations.")
                    on_shelf = new_total - on_loan
                    updates["NumStorage"] = on_shelf
                    updates["NumCanBorrow"] = on_shelf
                if not updates:
                    raise BusinessError("No changes were provided.")
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), bid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("BOOK_UPDATE", current_actor(), f"Updated book {bid}: {', '.join(updates)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise BusinessError("Book not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                if active:
                    raise BusinessError(f"This book has {active} copy(ies) on loan and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("BOOK_DELETE", current_actor(), f"Deleted book {bid}")
        return True, f"Book '{bid}' deleted successfully."

    def search_by_title(self, keyword):
        """Fuzzy search: returns all books whose title contains the keyword."""
        kw = _clean(keyword)
        if not kw:
            return []
        escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{escaped}%",),
        )

    def search_by_author(self, author):
        """Exact search by author name."""
        name = _clean(author)
        if not name:
            return []
        return self._query(f"SELECT {BOOK_COLUMNS} FROM book WHERE Auth = ? ORDER BY BookName", (name,))

    def search_by_category(self, category):
        """Filter search by category."""
        cat = _clean(category)
        if not cat:
            return []
        return self._query(f"SELECT {BOOK_COLUMNS} FROM book WHERE Category = ? ORDER BY BookName", (cat,))

    def search_by_id(self, book_id):
        """Exact search by book ID (at most one result)."""
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher):
        """Search by publisher name."""
        pub = _clean(publisher)
        if not pub:
            return []
        return self._query(f"SELECT {BOOK_COLUMNS} FROM book WHERE Publisher = ? ORDER BY BookName", (pub,))


book_service = BookService()
