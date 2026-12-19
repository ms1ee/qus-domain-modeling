"""Book catalogue and inventory management."""
from datetime import date

from config.settings import BORROW_LIMITS, LOW_STOCK_THRESHOLD
from utils.database import (
    DatabaseError,
    TransactionAbort,
    compact_reservation_queue,
    count_active_loans,
    db_manager,
    query_on,
    update_on,
)
from utils.logger import log_operation
from utils.validators import validator

BOOK_FIELDS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
               "NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _operator():
    from services.auth_service import current_operator  # lazy import avoids circular dependency
    return current_operator()


def _text(value):
    return "" if value is None else str(value).strip()


def _clean(value):
    text = _text(value)
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def process_reservation_queue(conn, book_id, today):
    """Assign newly available copies to queued users in queue order.
    Must be called inside a transaction. Returns the list of student IDs served."""
    fulfilled = []
    book = query_on(conn, "SELECT NumCanBorrow FROM book WHERE BookId = ?", (book_id,))
    if not book:
        return fulfilled
    available = book[0]["NumCanBorrow"]
    queue = query_on(
        conn,
        "SELECT r.StudentId, u.IsAdmin FROM user_book r JOIN user u ON u.StudentId = r.StudentId "
        "WHERE r.BookId = ? AND r.BookingState > 0 ORDER BY r.BookingState",
        (book_id,),
    )
    for entry in queue:
        if available <= 0:
            break
        limit = BORROW_LIMITS["admin" if entry["IsAdmin"] else "user"]
        if count_active_loans(conn, entry["StudentId"]) >= limit:
            continue
        update_on(
            conn,
            "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
            (today, entry["StudentId"], book_id),
        )
        update_on(conn, "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        available -= 1
        fulfilled.append(entry["StudentId"])
        log_operation("reservation_fulfilled", entry["StudentId"], f"book_id={book_id}")
    if fulfilled:
        compact_reservation_queue(conn, book_id)
    return fulfilled


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (bool success, str message)."""
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        stock_text = _clean(num_storage) or "0"

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_stock(stock_text),
        ]
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if query_on(conn, "SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    raise TransactionAbort(
                        f"Book ID '{bid}' already exists. Use 'update book' to change its information.")
                update_on(
                    conn,
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, category, publisher, publish_time, stock, stock),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Book could not be added because of a database error."
        log_operation("add_book", _operator(), f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copy/copies."

    def get_book_by_id(self, book_id):
        """Return the book row (dict) or None."""
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_FIELDS} FROM book WHERE BookId = ?",
                                            (_text(book_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def _search(self, where_sql, params=()):
        try:
            return db_manager.execute_query(
                f"SELECT {BOOK_FIELDS} FROM book WHERE {where_sql} ORDER BY BookName", params)
        except DatabaseError:
            return []

    def get_all_books(self):
        return self._search("1 = 1")

    def search_by_title(self, keyword):
        """Fuzzy search: every book whose title contains the keyword."""
        pattern = f"%{_escape_like(_text(keyword))}%"
        return self._search("BookName LIKE ? ESCAPE '\\'", (pattern,))

    def search_by_author(self, author):
        return self._search("Auth = ?", (_text(author),))

    def search_by_category(self, category):
        return self._search("Category = ?", (_text(category),))

    def search_by_publisher(self, publisher):
        return self._search("Publisher = ?", (_text(publisher),))

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book attributes; None keeps the current value. Inventory is kept consistent."""
        bid = _text(book_id)
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(_text(book_name)))
        if auth is not None:
            checks.append(validator.validate_author(_text(auth)))
        if category is not None:
            checks.append(validator.validate_category(_text(category)))
        if publisher is not None:
            checks.append(validator.validate_publisher(_text(publisher)))
        if publish_time is not None and _text(publish_time):
            checks.append(validator.validate_date(_text(publish_time)))
        if num_storage is not None:
            checks.append(validator.validate_stock(_text(num_storage)))
        for ok, msg in checks:
            if not ok:
                return False, msg

        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                rows = query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise TransactionAbort("Book not found.")
                old = rows[0]
                cols = {}
                if book_name is not None:
                    cols["BookName"] = _text(book_name)
                if auth is not None:
                    cols["Auth"] = _text(auth)
                if category is not None:
                    cols["Category"] = _clean(category)
                if publisher is not None:
                    cols["Publisher"] = _clean(publisher)
                if publish_time is not None:
                    cols["PublishTime"] = _clean(publish_time)
                if num_storage is not None:
                    new_storage = int(_text(num_storage))
                    borrowed = old["NumStorage"] - old["NumCanBorrow"]
                    if new_storage < borrowed:
                        raise TransactionAbort(
                            f"Stock cannot be lower than the {borrowed} copy/copies currently on loan.")
                    if new_storage < old["NumBookinged"]:
                        raise TransactionAbort(
                            f"Stock cannot be lower than the {old['NumBookinged']} pending reservation(s).")
                    cols["NumStorage"] = new_storage
                    cols["NumCanBorrow"] = new_storage - borrowed
                if not cols:
                    raise TransactionAbort("No changes were provided.")
                assignments = ", ".join(f"{column} = ?" for column in cols)
                update_on(
                    conn,
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(cols.values()) + (bid,),
                )
                if num_storage is not None and cols["NumCanBorrow"] > 0:
                    process_reservation_queue(conn, bid, today)
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_book", _operator(), f"book_id={bid} fields={','.join(cols)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no active loans and no pending reservations."""
        bid = _text(book_id)
        title = None
        try:
            with db_manager.transaction() as conn:
                rows = query_on(
                    conn,
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,))
                if not rows:
                    raise TransactionAbort("Book not found.")
                info = rows[0]
                on_loan = info["NumStorage"] - info["NumCanBorrow"]
                if on_loan > 0:
                    raise TransactionAbort(
                        f"Cannot delete: {on_loan} copy/copies are still on loan. Wait until they are returned.")
                if info["NumBookinged"] > 0:
                    raise TransactionAbort("Cannot delete: the book has pending reservations. Cancel them first.")
                title = info["BookName"]
                update_on(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", _operator(), f"book_id={bid} title={title}")
        return True, f"Book '{title}' (ID: {bid}) deleted."

    def get_low_stock_books(self, threshold=None):
        """Books whose stock quantity is below the threshold (default 3)."""
        limit = LOW_STOCK_THRESHOLD if threshold is None else threshold
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (limit,))
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Book details plus current loans and reservation queue. Returns dict or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book["BookId"],))
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book["BookId"],))
        except DatabaseError:
            return None
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
