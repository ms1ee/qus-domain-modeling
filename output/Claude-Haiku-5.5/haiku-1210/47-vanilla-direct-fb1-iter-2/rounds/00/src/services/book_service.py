"""Book catalogue management and inventory maintenance."""
import datetime
import sqlite3

from utils.database import db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.date.today().isoformat()


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_stock(value):
    """Validate a stock quantity. Returns (True, int) or (False, message)."""
    if isinstance(value, bool):
        return False, "Stock quantity must be a non-negative integer."
    text = "" if value is None else str(value).strip()
    ok, msg = validator.validate_stock_quantity(text)
    if not ok:
        return False, msg
    return True, int(text)


def first_error(*results):
    """Return the first error message from a sequence of (ok, msg) results, or None."""
    for ok, msg in results:
        if not ok:
            return msg
    return None


def assign_reserved_copies(conn, book_id, today, now) -> list:
    """Assign returned/available copies to the reservation queue in order.

    Must be called inside an open transaction. Returns the student IDs that
    received a copy automatically.
    """
    assigned = []
    while True:
        book = fetch_one(conn, "SELECT NumCanBorrow FROM book WHERE BookId = ?", (book_id,))
        if book is None or int(book["NumCanBorrow"]) <= 0:
            break
        head = fetch_one(
            conn,
            "SELECT StudentId, BookingState FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0 "
            "ORDER BY BookingState LIMIT 1",
            (book_id,),
        )
        if head is None:
            break
        position = int(head["BookingState"])
        conn.execute(
            "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
            "ReturnTime = NULL, UpdateTime = ? WHERE StudentId = ? AND BookId = ?",
            (today, now, head["StudentId"], book_id),
        )
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = ? "
            "WHERE BookId = ? AND BookingState > ?",
            (now, book_id, position),
        )
        conn.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
            "UpdateTime = ? WHERE BookId = ?",
            (now, book_id),
        )
        assigned.append(head["StudentId"])
        log_operation("reservation_assigned", head["StudentId"], f"book={book_id} queue#{position} auto-borrowed")
    return assigned


class BookService:
    """CRUD and search operations for books.

    Inventory model: NumStorage is the total number of copies owned, NumCanBorrow
    is the number of copies currently available for loan and NumBookinged is the
    number of queued reservations (never more than NumStorage).
    """

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = _clean(book_name) or ""
        book_id = _clean(book_id) or ""
        auth = _clean(auth) or ""
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)

        ok, stock = parse_stock(0 if num_storage is None else num_storage)
        if not ok:
            return False, stock
        err = first_error(
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        )
        if err:
            return False, err
        if publish_time is not None:
            ok, msg = validator.validate_date(publish_time)
            if not ok:
                return False, msg

        now = _now()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)):
                    return False, f"Book ID '{book_id}' already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)",
                    (book_name, book_id, auth, category, publisher, publish_time, stock, stock, now, now),
                )
        except sqlite3.IntegrityError:
            return False, f"Book ID '{book_id}' already exists."
        except sqlite3.Error as exc:
            log_error("add_book", str(exc))
            return False, "A database error occurred. The book was not added."
        log_operation("add_book", None, f"book_id={book_id} title={book_name} copies={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) was added with {stock} copies."

    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id) or "",))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def count_books(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
        return int(rows[0]["cnt"]) if rows else 0

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        clauses, params = [], []
        keyword = _clean(title)
        if keyword:
            escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        if _clean(author):
            clauses.append("Auth = ? COLLATE NOCASE")
            params.append(_clean(author))
        if _clean(category):
            clauses.append("Category = ? COLLATE NOCASE")
            params.append(_clean(category))
        if _clean(publisher):
            clauses.append("Publisher = ? COLLATE NOCASE")
            params.append(_clean(publisher))
        if _clean(book_id):
            clauses.append("BookId = ?")
            params.append(_clean(book_id))
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return db_manager.execute_query(f"SELECT * FROM book{where} ORDER BY BookId", params)

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update the provided fields (None means unchanged)."""
        book_id = _clean(book_id) or ""
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg

        updates, checks = {}, []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
            updates["BookName"] = _clean(book_name)
        if auth is not None:
            checks.append(validator.validate_author(auth))
            updates["Auth"] = _clean(auth)
        if category is not None:
            checks.append(validator.validate_category(category))
            updates["Category"] = _clean(category)
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
            updates["Publisher"] = _clean(publisher)
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
            updates["PublishTime"] = _clean(publish_time)
        new_total = None
        if num_storage is not None:
            ok, parsed = parse_stock(num_storage)
            if not ok:
                return False, parsed
            new_total = parsed
        err = first_error(*checks)
        if err:
            return False, err

        assigned = []
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                if new_total is not None:
                    total = int(book["NumStorage"])
                    available = int(book["NumCanBorrow"])
                    on_loan = total - available
                    booked = int(book["NumBookinged"])
                    if new_total < on_loan:
                        return False, (f"Stock quantity cannot be lower than {on_loan}, "
                                       "the number of copies currently on loan.")
                    if new_total < booked:
                        return False, (f"Stock quantity cannot be lower than {booked}, "
                                       "the current reservation count.")
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_total - on_loan
                if not updates:
                    return False, "No changes were specified."
                now = _now()
                updates["UpdateTime"] = now
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(f"UPDATE book SET {assignments} WHERE BookId = ?",
                             (*updates.values(), book_id))
                if new_total is not None:
                    assigned = assign_reserved_copies(conn, book_id, _today(), now)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "A database error occurred. The update was not saved."
        log_operation("update_book", None, f"book_id={book_id} changed={sorted(k for k in updates if k != 'UpdateTime')}")
        message = "Book information updated and confirmed in the database."
        if assigned:
            message += f" {len(assigned)} reservation(s) were automatically assigned."
        return True, message

    def delete_book(self, book_id):
        """Delete a book. Refused when any circulation record exists for it."""
        book_id = _clean(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)) is None:
                    return False, "Book not found."
                records = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (book_id,))
                count = int(records["cnt"]) if records else 0
                if count > 0:
                    return False, (f"Cannot delete book {book_id}: it has {count} circulation record(s).")
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "A database error occurred. The book was not deleted."
        log_operation("delete_book", None, f"book_id={book_id}")
        return True, f"Book {book_id} was deleted."

    def get_inventory(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        total = int(book["NumStorage"] or 0)
        available = int(book["NumCanBorrow"] or 0)
        return {
            "total": total,
            "available": available,
            "on_loan": total - available,
            "reserved": int(book["NumBookinged"] or 0),
        }


book_service = BookService()
