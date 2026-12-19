"""Book catalogue service: CRUD operations, multi-condition search and inventory maintenance."""
from models.entities import Book
from services.auth_service import auth_service
from services.errors import DB_ERROR_MESSAGE, DB_EXCEPTIONS, BusinessError
from utils.database import db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

SEARCH_FIELDS = ("title", "author", "category", "id", "publisher")


def _text(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _loaned_in(conn, book_id):
    row = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,))
    return int(row["c"]) if row else 0


class BookService:
    """Business operations on book records and their inventory counters."""

    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(r) for r in rows]

    def count_loaned(self, book_id):
        """Number of copies of a book currently on loan."""
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (_text(book_id),)
        )
        return int(rows[0]["c"]) if rows else 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        cat = _text(category)
        pub = _text(publisher)
        pt = _text(publish_time)
        stock_text = "0" if num_storage is None or _text(num_storage) == "" else _text(num_storage)

        for ok, err in (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pt),
            validator.validate_stock(stock_text),
        ):
            if not ok:
                return False, err
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use the update function to modify the existing record."
        stock = int(stock_text)
        rows = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat or None, pub or None, pt or None, stock, stock),
        )
        if rows != 1:
            return False, DB_ERROR_MESSAGE
        log_operation("add_book", auth_service.current_actor(), f"book={bid} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a value; an empty string clears an optional field."""
        bid = _text(book_id)
        updates = {}
        if book_name is not None:
            ok, err = validator.validate_book_name(book_name)
            if not ok:
                return False, err
            updates["BookName"] = _text(book_name)
        if auth is not None:
            ok, err = validator.validate_author(auth)
            if not ok:
                return False, err
            updates["Auth"] = _text(auth)
        if category is not None:
            ok, err = validator.validate_category(category)
            if not ok:
                return False, err
            updates["Category"] = _text(category) or None
        if publisher is not None:
            ok, err = validator.validate_publisher(publisher)
            if not ok:
                return False, err
            updates["Publisher"] = _text(publisher) or None
        if publish_time is not None:
            ok, err = validator.validate_optional_date(publish_time)
            if not ok:
                return False, err
            updates["PublishTime"] = _text(publish_time) or None
        new_stock = None
        if num_storage is not None:
            ok, err = validator.validate_stock(str(num_storage))
            if not ok:
                return False, err
            new_stock = int(num_storage)
        if not updates and new_stock is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    raise BusinessError("Book not found.")
                if new_stock is not None:
                    delta = new_stock - int(row["NumStorage"] or 0)
                    available = int(row["NumCanBorrow"] or 0) + delta
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = max(0, min(new_stock, available))
                clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(updates.values()) + (bid,),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DB_EXCEPTIONS as exc:
            log_error("update_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("update_book", auth_service.current_actor(), f"book={bid}")
        return True, f"Book '{bid}' information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Refused while it has active loans or reservations."""
        bid = _text(book_id)
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                    raise BusinessError("Book not found.")
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                )["c"]
                if active:
                    raise BusinessError("This book cannot be deleted while it has active loans or reservations.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DB_EXCEPTIONS as exc:
            log_error("delete_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("delete_book", auth_service.current_actor(), f"book={bid}")
        return True, f"Book '{bid}' deleted."

    def search_books(self, field, keyword):
        """Search books. field is one of: title (fuzzy), author, category, id, publisher (exact)."""
        field = _text(field).lower()
        kw = _text(keyword)
        if field not in SEARCH_FIELDS or not kw or len(kw) > 30:
            return []
        if field == "title":
            sql = "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName"
            params = (f"%{_escape_like(kw)}%",)
        elif field == "author":
            sql = "SELECT * FROM book WHERE Auth = ? COLLATE NOCASE ORDER BY BookName"
            params = (kw,)
        elif field == "category":
            sql = "SELECT * FROM book WHERE Category = ? COLLATE NOCASE ORDER BY BookName"
            params = (kw,)
        elif field == "id":
            sql = "SELECT * FROM book WHERE BookId = ?"
            params = (kw,)
        else:
            sql = "SELECT * FROM book WHERE Publisher = ? COLLATE NOCASE ORDER BY BookName"
            params = (kw,)
        return [Book.from_row(r) for r in db_manager.execute_query(sql, params)]

    def get_book_circulation(self, book_id):
        """Return the circulation records of one book, joined with borrower names."""
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? ORDER BY ub.BorrowState DESC, ub.BookingState ASC, ub.BorrowTime DESC",
            (_text(book_id),),
        )


book_service = BookService()
