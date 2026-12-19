"""Book information service: CRUD, search, inventory and status queries."""
from services.session import actor
from utils.database import DatabaseError, db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")

UPDATE_FIELD_MAP = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}

SEARCH_CONDITIONS = {
    "title": "BookName LIKE ?",
    "author": "Auth = ?",
    "category": "Category = ?",
    "book_id": "BookId = ?",
    "publisher": "Publisher = ?",
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _parse_quantity(value):
    text = _clean(value)
    ok, _ = validator.validate_quantity(text)
    if not ok:
        return None
    return int(text)


class BookService:
    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName")
        except DatabaseError:
            return []

    def search_books(self, by, keyword):
        """Search by 'title' (fuzzy), 'author', 'category', 'book_id' or 'publisher' (exact)."""
        condition = SEARCH_CONDITIONS.get(by)
        kw = _clean(keyword)
        if condition is None or not kw:
            return []
        param = f"%{kw}%" if by == "title" else kw
        try:
            return db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book WHERE {condition} ORDER BY BookName", (param,))
        except DatabaseError:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a new book. Duplicate book IDs are rejected. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        pt = _clean(publish_time) or None
        for ok, msg in (validator.validate_book_title(name), validator.validate_book_id(bid),
                        validator.validate_author(author), validator.validate_category(cat),
                        validator.validate_publisher(pub)):
            if not ok:
                return False, msg
        if pt is not None:
            ok, msg = validator.validate_date(pt)
            if not ok:
                return False, msg
        if num_storage in (None, ""):
            num_storage = 0
        qty = _parse_quantity(num_storage)
        if qty is None:
            return False, "Stock quantity must be a non-negative integer."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID '{bid}' already exists. Use the update function to modify it."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pt, qty, qty),
                )
        except DatabaseError as exc:
            log_error("add_book", str(exc))
            return False, "Adding the book failed because of a database error."
        log_operation("add_book", actor(), f"book_id={bid} stock={qty}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {qty} copies."

    def update_book(self, book_id, **changes):
        """Update book fields. Keyword names: book_name, auth, category, publisher,
        publish_time, num_storage. Returns (success, message)."""
        bid = _clean(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        updates = {}
        for key, value in changes.items():
            if key not in UPDATE_FIELD_MAP:
                return False, f"Unknown field: {key}"
            if key == "book_name":
                ok, msg = validator.validate_book_title(value)
                value = _clean(value)
            elif key == "auth":
                ok, msg = validator.validate_author(value)
                value = _clean(value)
            elif key == "category":
                ok, msg = validator.validate_category(value)
                value = _clean(value) or None
            elif key == "publisher":
                ok, msg = validator.validate_publisher(value)
                value = _clean(value) or None
            elif key == "publish_time":
                value = _clean(value) or None
                ok, msg = (True, "") if value is None else validator.validate_date(value)
            else:  # num_storage
                qty = _parse_quantity(value)
                ok, msg = (True, "") if qty is not None else (False, "Stock quantity must be a non-negative integer.")
                value = qty
            if not ok:
                return False, msg
            updates[UPDATE_FIELD_MAP[key]] = value
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                                 (bid,))
                if book is None:
                    return False, f"Book '{bid}' was not found."
                if "NumStorage" in updates:
                    new_storage = updates["NumStorage"]
                    borrowed = book["NumStorage"] - book["NumCanBorrow"]
                    if new_storage < borrowed:
                        return False, f"Stock cannot be lower than the {borrowed} copies currently on loan."
                    if new_storage < book["NumBookinged"]:
                        return False, (f"Stock cannot be lower than the {book['NumBookinged']} "
                                       "pending reservations.")
                    updates["NumCanBorrow"] = new_storage - borrowed
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(updates.values()) + (bid,),
                )
        except DatabaseError as exc:
            log_error("update_book", str(exc))
            return False, "Update failed because of a database error."
        log_operation("update_book", actor(), f"book_id={bid} fields={','.join(updates)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book with no active loans and no pending reservations. Returns (success, message)."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book '{bid}' was not found."
                active = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                                         "WHERE BookId = ? AND BorrowState = 1", (bid,))["cnt"]
                if active:
                    return False, f"Cannot delete: {active} copy(ies) are currently on loan."
                queued = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                                         "WHERE BookId = ? AND BookingState > 0", (bid,))["cnt"]
                if queued:
                    return False, f"Cannot delete: {queued} reservation(s) are pending."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", actor(), f"book_id={bid}")
        return True, f"Book '{book['BookName']}' (ID: {bid}) has been deleted."

    def get_book_status(self, book_id):
        """Detailed book information with circulation status, or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        try:
            borrowers = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime", (bid,))
            queue = db_manager.execute_query(
                "SELECT BookingState AS Position, StudentId FROM user_book "
                "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState", (bid,))
            times = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                "AND (BorrowState = 1 OR ReturnTime IS NOT NULL)", (bid,))[0]["cnt"]
        except DatabaseError:
            return None
        return {"book": book, "borrowers": borrowers, "queue": queue, "times_borrowed": times}


book_service = BookService()
