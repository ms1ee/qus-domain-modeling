"""Book information management, search and inventory maintenance.

Inventory model:
  NumStorage   - copies currently on the shelf (decreases on borrow, increases on return)
  NumCanBorrow - copies available for loan (mirrors NumStorage)
  NumBookinged - length of the reservation queue
  Total copies = NumStorage + active loans.
"""
from services.auth_service import auth_service
from utils.database import DB_UNAVAILABLE_MESSAGE, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import parse_non_negative_int, validator

BOOK_SELECT = ("SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, "
               "NumStorage, NumCanBorrow, NumBookinged FROM book")

UPDATE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    return _clean(value) or None


def loaned_count(conn, book_id):
    return conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
        (book_id,)).fetchone()["c"]


def queued_count(conn, book_id):
    return conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0",
        (book_id,)).fetchone()["c"]


def recalculate_inventory(conn, book_id):
    """Keep NumCanBorrow and NumBookinged consistent with NumStorage and the reservation queue."""
    stock_row = conn.execute("SELECT NumStorage FROM book WHERE BookId = ?", (book_id,)).fetchone()
    if stock_row is None:
        return False
    queued = queued_count(conn, book_id)
    conn.execute(
        "UPDATE book SET NumCanBorrow = ?, NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ?", (max(stock_row["NumStorage"], 0), queued, book_id))
    return True


def renumber_queue(conn, book_id):
    """Make reservation queue positions consecutive starting at 1."""
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState, RecordId", (book_id,)).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                     (position, row["RecordId"]))


def _like_escape(keyword):
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _validate_text_field(key, value):
    """Return (ok, message, stored_value) for a text book field."""
    if key == "book_name":
        ok, message = validator.validate_book_title(value)
        return ok, message, _clean(value)
    if key == "auth":
        ok, message = validator.validate_author(value)
        return ok, message, _clean(value)
    if key == "category":
        ok, message = validator.validate_category(value)
        return ok, message, _optional(value)
    if key == "publisher":
        ok, message = validator.validate_publisher(value)
        return ok, message, _optional(value)
    if key == "publish_time":
        ok, message = validator.validate_optional_date(value)
        return ok, message, _optional(value)
    return False, f"Unknown book field: {key}.", None


class BookService:
    """CRUD and search operations for books."""

    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _optional(category)
        pub = _optional(publisher)
        pub_time = _optional(publish_time)
        qty_raw = 0 if num_storage is None or _clean(num_storage) == "" else num_storage

        checks = (validator.validate_book_title(name),
                  validator.validate_book_id(bid),
                  validator.validate_author(author),
                  validator.validate_category(cat or ""),
                  validator.validate_publisher(pub or ""),
                  validator.validate_optional_date(pub_time or ""),
                  validator.validate_non_negative_int(qty_raw))
        for ok, message in checks:
            if not ok:
                return False, message
        qty = int(_clean(qty_raw))

        try:
            with db_manager.transaction() as conn:
                existing = conn.execute(
                    "SELECT BookName, NumStorage FROM book WHERE BookId = ?", (bid,)).fetchone()
                if existing is not None:
                    if qty <= 0:
                        return False, (f"Book ID '{bid}' already exists ('{existing['BookName']}'). "
                                       "Enter a quantity greater than 0 to add more copies.")
                    conn.execute("UPDATE book SET NumStorage = NumStorage + ? WHERE BookId = ?",
                                 (qty, bid))
                    recalculate_inventory(conn, bid)
                    total = conn.execute("SELECT NumStorage FROM book WHERE BookId = ?",
                                         (bid,)).fetchone()["NumStorage"] + loaned_count(conn, bid)
                    log_operation("add_book", auth_service.actor_id(),
                                  f"Added {qty} copies to existing book {bid}")
                    return True, (f"Book ID '{bid}' already existed. {qty} copies were added to the "
                                  f"existing record; total copies are now {total}.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pub_time, qty, qty))
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        log_operation("add_book", auth_service.actor_id(), f"Added book {bid} ({name})")
        return True, f"Book '{name}' (ID: {bid}) was added successfully with {qty} copies."

    def get_book_by_id(self, book_id):
        rows = self._query(BOOK_SELECT + " WHERE BookId = ?", (_clean(book_id),))
        return rows[0] if rows else None

    def search_by_book_id(self, book_id):
        return self.get_book_by_id(book_id)

    def get_all_books(self):
        return self._query(BOOK_SELECT + " ORDER BY BookId")

    def search_by_title(self, keyword):
        kw = _clean(keyword)
        if not kw:
            return []
        pattern = f"%{_like_escape(kw)}%"
        return self._query(BOOK_SELECT + " WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
                           (pattern,))

    def search_by_author(self, author):
        return self._query(BOOK_SELECT + " WHERE Auth = ? ORDER BY BookName", (_clean(author),))

    def search_by_category(self, category):
        return self._query(BOOK_SELECT + " WHERE Category = ? ORDER BY BookName",
                           (_clean(category),))

    def search_by_publisher(self, publisher):
        return self._query(BOOK_SELECT + " WHERE Publisher = ? ORDER BY BookName",
                           (_clean(publisher),))

    def count_books(self):
        rows = self._query("SELECT COUNT(*) AS c FROM book")
        return rows[0]["c"] if rows else 0

    def update_book(self, book_id, updates):
        """updates: dict with keys book_name, auth, category, publisher, publish_time, num_storage.

        num_storage sets the TOTAL number of copies (shelf copies = total - copies on loan).
        """
        bid = _clean(book_id)
        if not updates:
            return False, "No changes were provided."
        assignments, params = [], []
        new_total = None
        for key, value in updates.items():
            if key == "num_storage":
                ok, message = validator.validate_non_negative_int(value)
                if not ok:
                    return False, message
                new_total = int(_clean(value))
                continue
            column = UPDATE_FIELDS.get(key)
            if column is None:
                return False, f"Unknown book field: {key}."
            ok, message, stored = _validate_text_field(key, value)
            if not ok:
                return False, message
            assignments.append(f"{column} = ?")
            params.append(stored)

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, f"Book ID '{bid}' does not exist."
                if new_total is not None:
                    loaned = loaned_count(conn, bid)
                    queued = queued_count(conn, bid)
                    if new_total < loaned:
                        return False, f"Total copies cannot be lower than the {loaned} copies currently on loan."
                    if new_total < queued:
                        return False, f"Total copies cannot be lower than the {queued} pending reservation(s)."
                    assignments.append("NumStorage = ?")
                    params.append(new_total - loaned)
                if not assignments:
                    return False, "No changes were provided."
                sql = "UPDATE book SET " + ", ".join(assignments) + \
                      ", UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?"
                conn.execute(sql, tuple(params) + (bid,))
                recalculate_inventory(conn, bid)
                title = row["BookName"]
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        changed = ", ".join(updates.keys())
        log_operation("update_book", auth_service.actor_id(), f"Updated book {bid}: {changed}")
        return True, f"Book '{title}' (ID: {bid}) was updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books with no circulation records can be deleted."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, f"Book ID '{bid}' does not exist."
                records = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)).fetchone()["c"]
                if records > 0:
                    return False, (f"Cannot delete '{row['BookName']}': it has {records} circulation "
                                   "record(s). Only books without circulation records can be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        log_operation("delete_book", auth_service.actor_id(), f"Deleted book {bid}")
        return True, f"Book '{row['BookName']}' (ID: {bid}) was deleted."


book_service = BookService()
