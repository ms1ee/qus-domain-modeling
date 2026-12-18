"""Book management service: CRUD, multi-condition search and inventory helpers."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import (
    BusinessRuleError,
    DatabaseError,
    db_manager,
    query_on,
    reorder_reservation_queue,
    update_on,
)
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_COLUMNS = "BookId, BookName, Auth, Category, Publisher, PublishTime, NumStorage, NumCanBorrow, NumBookinged"


def _clean(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    # ----- CRUD ------------------------------------------------------------
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a new book with all 7 attributes. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        pub_time = _clean(publish_time)
        qty_text = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)

        for ok, err in (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_publish_time(pub_time),
            validator.validate_non_negative_int(qty_text),
        ):
            if not ok:
                return False, err
        qty = int(qty_text)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat or None, pub or None, pub_time or None, qty, qty),
            )
        except DatabaseError:
            return False, "Adding the book failed because of a database error."
        log_operation("add_book", "admin", f"book={bid} title={name} stock={qty}")
        return True, f"Book '{name}' ({bid}) added successfully with {qty} copies."

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def list_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def count_books(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]
        except DatabaseError:
            return 0

    def count_copies(self):
        try:
            total = db_manager.execute_query("SELECT SUM(NumStorage) AS t FROM book")[0]["t"]
            return int(total or 0)
        except DatabaseError:
            return 0

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        """Update book fields. None means keep the current value; '' clears optional fields."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError("Book not found.")
                cur = rows[0]
                new_name = cur["BookName"]
                new_auth = cur["Auth"]
                new_cat = cur["Category"]
                new_pub = cur["Publisher"]
                new_time = cur["PublishTime"]
                storage = cur["NumStorage"]
                can_borrow = cur["NumCanBorrow"]

                if book_name is not None:
                    ok, err = validator.validate_book_name(book_name)
                    if not ok:
                        raise BusinessRuleError(err)
                    new_name = _clean(book_name)
                if auth is not None:
                    ok, err = validator.validate_author(auth)
                    if not ok:
                        raise BusinessRuleError(err)
                    new_auth = _clean(auth)
                if category is not None:
                    ok, err = validator.validate_category(category)
                    if not ok:
                        raise BusinessRuleError(err)
                    new_cat = _clean(category) or None
                if publisher is not None:
                    ok, err = validator.validate_publisher(publisher)
                    if not ok:
                        raise BusinessRuleError(err)
                    new_pub = _clean(publisher) or None
                if publish_time is not None:
                    ok, err = validator.validate_publish_time(publish_time)
                    if not ok:
                        raise BusinessRuleError(err)
                    new_time = _clean(publish_time) or None
                if num_storage is not None:
                    ok, err = validator.validate_non_negative_int(num_storage)
                    if not ok:
                        raise BusinessRuleError(err)
                    qty = int(_clean(num_storage))
                    on_loan = storage - can_borrow
                    if qty < on_loan:
                        raise BusinessRuleError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                    if cur["NumBookinged"] > qty:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {cur['NumBookinged']} pending reservations."
                        )
                    storage = qty
                    can_borrow = qty - on_loan

                update_on(
                    conn,
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, PublishTime = ?, "
                    "NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_name, new_auth, new_cat, new_pub, new_time, storage, can_borrow, bid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_book", "admin", f"book={bid} updated")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book with its circulation records. Refused while copies are on loan."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = query_on(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError("Book not found.")
                active = query_on(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )[0]["c"]
                if active > 0:
                    raise BusinessRuleError(f"Cannot delete: {active} copy(ies) are currently on loan.")
                update_on(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                update_on(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
                reorder_reservation_queue(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        except Exception as exc:  # noqa: BLE001
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to an unexpected error."
        log_operation("delete_book", "admin", f"book={bid} deleted")
        return True, f"Book '{bid}' deleted successfully."

    # ----- search ----------------------------------------------------------
    def _search(self, sql, params):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def search_by_title(self, keyword):
        """Fuzzy title search (partial match)."""
        kw = _clean(keyword)
        if not kw:
            return []
        return self._search(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{_escape_like(kw)}%",),
        )

    def search_by_author(self, author):
        return self._search(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Auth = ? ORDER BY BookName", (_clean(author),)
        )

    def search_by_category(self, category):
        return self._search(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Category = ? ORDER BY BookName", (_clean(category),)
        )

    def search_by_id(self, book_id):
        return self._search(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (_clean(book_id),))

    def search_by_publisher(self, publisher):
        return self._search(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Publisher = ? ORDER BY BookName", (_clean(publisher),)
        )

    # ----- status and statistics -------------------------------------------
    def get_book_status(self, book_id):
        """Return book info with current loans and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = self._search(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (bid,),
        )
        reservations = self._search(
            "SELECT StudentId, BookingState AS QueueNumber FROM user_book WHERE BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        return {"book": book, "loans": loans, "reservations": reservations}

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return self._search(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (int(threshold),),
        )

    def get_circulation_frequency(self):
        """Books sorted by circulation count (descending). Reservations are not counted."""
        return self._search(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, "
            "COUNT(CASE WHEN ub.BookingState = 0 THEN 1 END) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName",
            (),
        )


book_service = BookService()
