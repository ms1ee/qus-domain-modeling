"""Book catalogue service: CRUD operations, multi-condition search and stock rules."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    """Escape LIKE wildcards; the escape character is '!'."""
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class BookService:
    """Book management operations. Permission checks are performed by the menus."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Duplicate IDs are rejected. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        ptime = _clean(publish_time)
        stock_text = _clean(num_storage) or "0"
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(ptime),
            validator.validate_stock(stock_text),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if db_manager.query_on(conn, "SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    return False, (f"Book ID '{bid}' already exists. Duplicate IDs are rejected; "
                                   "use 'Update book' to change its record.")
                db_manager.update_on(
                    conn,
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat or None, pub or None, ptime or None, stock, stock),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", _actor(), f"book_id={bid} stock={stock}")
        return True, f"Book '{name}' (ID {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the book record or None."""
        rows = self._query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        return rows[0] if rows else None

    def get_all_books(self):
        return self._query("SELECT * FROM book ORDER BY BookId")

    def search_by_title(self, keyword):
        """Fuzzy match: every book whose title contains the keyword."""
        kw = _clean(keyword)
        if not kw:
            return []
        return self._query(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '!' ORDER BY BookId",
            (f"%{_escape_like(kw)}%",),
        )

    def search_by_author(self, author):
        """Exact match on author."""
        return self._query("SELECT * FROM book WHERE Auth = ? ORDER BY BookId", (_clean(author),))

    def search_by_category(self, category):
        """All books in the given category."""
        return self._query("SELECT * FROM book WHERE Category = ? ORDER BY BookId", (_clean(category),))

    def search_by_book_id(self, book_id):
        """Exact match on book ID (at most one record)."""
        return self._query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))

    def search_by_publisher(self, publisher):
        """All books from the given publisher."""
        return self._query("SELECT * FROM book WHERE Publisher = ? ORDER BY BookId", (_clean(publisher),))

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None or '' keeps the current value.

        Changing num_storage sets the total number of copies; the available
        count is recalculated as total minus copies currently on loan.
        Returns (success, message).
        """
        bid = _clean(book_id)
        updates = {}
        if _clean(book_name):
            ok, msg = validator.validate_book_name(_clean(book_name))
            if not ok:
                return False, msg
            updates["BookName"] = _clean(book_name)
        if _clean(auth):
            ok, msg = validator.validate_author(_clean(auth))
            if not ok:
                return False, msg
            updates["Auth"] = _clean(auth)
        if _clean(category):
            ok, msg = validator.validate_category(_clean(category))
            if not ok:
                return False, msg
            updates["Category"] = _clean(category)
        if _clean(publisher):
            ok, msg = validator.validate_publisher(_clean(publisher))
            if not ok:
                return False, msg
            updates["Publisher"] = _clean(publisher)
        if _clean(publish_time):
            ok, msg = validator.validate_date(_clean(publish_time))
            if not ok:
                return False, msg
            updates["PublishTime"] = _clean(publish_time)
        new_total = None
        if _clean(num_storage) != "":
            ok, msg = validator.validate_stock(_clean(num_storage))
            if not ok:
                return False, msg
            new_total = int(_clean(num_storage))
        if not updates and new_total is None:
            return False, "No changes were entered."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book '{bid}' was not found."
                book = rows[0]
                if new_total is not None:
                    loaned = int(db_manager.query_on(
                        conn,
                        "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                        (bid,),
                    )[0]["cnt"])
                    if new_total < loaned:
                        return False, f"Stock cannot be lower than the {loaned} copies currently on loan."
                    reserved = int(book["NumBookinged"] or 0)
                    if new_total < reserved:
                        return False, (f"Stock cannot be lower than the {reserved} active reservation(s).")
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_total - loaned
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                db_manager.update_on(
                    conn,
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(updates.values()) + (bid,),
                )
                refreshed = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", _actor(), f"book_id={bid} fields={','.join(updates.keys())}")
        current = refreshed[0]
        return True, (f"Book '{current['BookName']}' (ID {bid}) updated. "
                      f"Stock: {current['NumStorage']} total, {current['NumCanBorrow']} available.")

    def delete_book(self, book_id):
        """Delete a book with no active loans or reservations. Returns (success, message)."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book '{bid}' was not found."
                loans = int(db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )[0]["cnt"])
                if loans:
                    return False, f"Cannot delete: {loans} copy(ies) are currently on loan."
                queue = int(db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                )[0]["cnt"])
                if queue:
                    return False, "Cannot delete: the book has an active reservation queue."
                db_manager.update_on(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.update_on(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
                name = rows[0]["BookName"]
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", _actor(), f"book_id={bid}")
        return True, f"Book '{name}' (ID {bid}) has been deleted."

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []


book_service = BookService()
