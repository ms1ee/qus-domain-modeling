"""Book catalogue and inventory management."""
from models.book import Book
from services.auth_service import auth_service
from utils.database import (
    DB_ERROR_MESSAGE,
    BusinessError,
    DatabaseError,
    db_manager,
    escape_like,
)
from utils.logger import log_operation
from utils.validators import first_error, validator


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _opt(value):
    text = _text(value)
    return text or None


class BookService:
    """Business operations on books."""

    SEARCH_MODES = ("title", "author", "category", "book_id", "publisher")

    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def count_books(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS total FROM book")[0]["total"])
        except DatabaseError:
            return 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        cat = _opt(category)
        pub = _opt(publisher)
        pub_time = _opt(publish_time)
        stock_text = _text(num_storage) if num_storage is not None else "0"
        error = first_error([
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat or ""),
            validator.validate_publisher(pub or ""),
            validator.validate_date(pub_time) if pub_time is not None else (True, ""),
            validator.validate_non_negative_int(stock_text),
        ])
        if error:
            return False, error
        stock = int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone():
                    raise BusinessError(
                        f"Book ID '{bid}' already exists. Use the edit function to change its record.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pub_time, stock, stock),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_ADD", auth_service.actor_id(), f"book={bid} copies={stock}")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = _text(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                new_name = row["BookName"]
                new_auth = row["Auth"]
                new_cat = row["Category"]
                new_pub = row["Publisher"]
                new_pub_time = row["PublishTime"]
                if book_name is not None:
                    ok, message = validator.validate_book_title(book_name)
                    if not ok:
                        raise BusinessError(message)
                    new_name = _text(book_name)
                if auth is not None:
                    ok, message = validator.validate_author(auth)
                    if not ok:
                        raise BusinessError(message)
                    new_auth = _text(auth)
                if category is not None:
                    ok, message = validator.validate_category(category)
                    if not ok:
                        raise BusinessError(message)
                    new_cat = _opt(category)
                if publisher is not None:
                    ok, message = validator.validate_publisher(publisher)
                    if not ok:
                        raise BusinessError(message)
                    new_pub = _opt(publisher)
                if publish_time is not None:
                    ok, message = validator.validate_date(publish_time)
                    if not ok:
                        raise BusinessError(message)
                    new_pub_time = _text(publish_time)

                total = int(row["NumStorage"] or 0)
                available = int(row["NumCanBorrow"] or 0)
                reserved = int(row["NumBookinged"] or 0)
                if num_storage is not None:
                    ok, message = validator.validate_non_negative_int(num_storage)
                    if not ok:
                        raise BusinessError(message)
                    new_total = int(_text(num_storage))
                    on_loan = total - available
                    if new_total < on_loan:
                        raise BusinessError(
                            f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan.")
                    if new_total < reserved:
                        raise BusinessError(
                            f"Stock cannot be lower than the {reserved} active reservation(s).")
                    total = new_total
                    available = new_total - on_loan

                conn.execute(
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, PublishTime = ?, "
                    "NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_name, new_auth, new_cat, new_pub, new_pub_time, total, available, bid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_UPDATE", auth_service.actor_id(), f"book={bid}")
        return True, f"Book '{bid}' information updated successfully."

    def delete_book(self, book_id):
        bid = _text(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                if int(row["NumCanBorrow"] or 0) != int(row["NumStorage"] or 0):
                    raise BusinessError("This book has copies on loan and cannot be deleted.")
                if int(row["NumBookinged"] or 0) > 0:
                    raise BusinessError("This book has active reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_DELETE", auth_service.actor_id(), f"book={bid}")
        return True, f"Book '{bid}' has been deleted."

    def search_books(self, by: str, keyword) -> list:
        """Search by 'title' (fuzzy), 'author', 'category', 'book_id' or 'publisher' (exact)."""
        kw = _text(keyword)
        if by not in self.SEARCH_MODES or first_error([validator.validate_search_keyword(kw)]):
            return []
        try:
            if by == "title":
                rows = db_manager.execute_query(
                    "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
                    (f"%{escape_like(kw)}%",))
            else:
                column = {"author": "Auth", "category": "Category",
                          "book_id": "BookId", "publisher": "Publisher"}[by]
                rows = db_manager.execute_query(
                    f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName", (kw,))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]


book_service = BookService()
