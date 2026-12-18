"""Book catalogue management and inventory helpers."""
from models.entities import Book
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean, validator

BOOK_SELECT = (
    "SELECT BookName AS bookName, BookId AS bookId, Auth AS author, Category AS category, "
    "Publisher AS publisher, PublishTime AS publishTime, NumStorage AS numStorage, "
    "NumCanBorrow AS numCanBorrow, NumBookinged AS numBookinged, "
    "CreateTime AS createTime, UpdateTime AS updateTime FROM book"
)


def sync_book_inventory(conn, book_id):
    """Recalculate the available and reserved quantities of a book inside a transaction."""
    row = conn.execute("SELECT NumStorage FROM book WHERE BookId = ?", (book_id,)).fetchone()
    if row is None:
        return
    storage = max(0, int(row["NumStorage"] or 0))
    queued = conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (book_id,)
    ).fetchone()["c"]
    conn.execute(
        "UPDATE book SET NumCanBorrow = ?, NumBookinged = ? WHERE BookId = ?",
        (storage, queued, book_id),
    )


def shift_queue_after(conn, book_id, position):
    """Move reservations behind a removed queue position one place forward."""
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        if num_storage is None:
            num_storage = 0
        name = clean(book_name)
        bid = clean(book_id)
        author = clean(auth)
        cat = clean(category) or None
        pub = clean(publisher) or None
        ptime = clean(publish_time) or None
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_publish_time(ptime),
            validator.validate_non_negative_int(num_storage),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(clean(num_storage))
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "A book with this ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", "admin", f"Added book {bid} '{name}' stock={stock}")
        return True, f"Book '{name}' ({bid}) added successfully."

    def get_book_by_id(self, book_id):
        bid = clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(BOOK_SELECT + " WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query(BOOK_SELECT + " ORDER BY BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def count_books(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"])
        except DatabaseError:
            return 0

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact."""
        clauses, params = [], []
        keyword = clean(title)
        if keyword:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(keyword)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            text = clean(value)
            if text:
                clauses.append(f"{column} = ?")
                params.append(text)
        sql = BOOK_SELECT
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def list_low_stock(self, threshold=3):
        try:
            rows = db_manager.execute_query(BOOK_SELECT + " WHERE NumStorage < ? ORDER BY NumStorage, BookId",
                                            (threshold,))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        updates, params, changed = [], [], []
        if book_name is not None:
            ok, msg = validator.validate_book_name(book_name)
            if not ok:
                return False, msg
            updates.append("BookName = ?")
            params.append(clean(book_name))
            changed.append("title")
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            updates.append("Auth = ?")
            params.append(clean(auth))
            changed.append("author")
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            updates.append("Category = ?")
            params.append(clean(category) or None)
            changed.append("category")
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            updates.append("Publisher = ?")
            params.append(clean(publisher) or None)
            changed.append("publisher")
        if publish_time is not None:
            ok, msg = validator.validate_publish_time(publish_time)
            if not ok:
                return False, msg
            updates.append("PublishTime = ?")
            params.append(clean(publish_time) or None)
            changed.append("publish time")
        if num_storage is not None:
            ok, msg = validator.validate_non_negative_int(num_storage)
            if not ok:
                return False, msg
            updates.append("NumStorage = ?")
            params.append(int(clean(num_storage)))
            changed.append("stock")
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                conn.execute(f"UPDATE book SET {', '.join(updates)} WHERE BookId = ?",
                             tuple(params + [bid]))
                if num_storage is not None:
                    sync_book_inventory(conn, bid)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", "admin", f"Updated {bid}: {', '.join(changed)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        bid = clean(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                exists = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if exists is None:
                    return False, "Book not found."
                records = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["c"]
                if records > 0:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", "admin", f"Deleted book {bid}")
        return True, f"Book '{bid}' deleted successfully."


book_service = BookService()
