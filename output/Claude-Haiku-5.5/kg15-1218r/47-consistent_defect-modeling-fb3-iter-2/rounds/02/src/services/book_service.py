"""Book catalogue management: CRUD, search and inventory fields."""

from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean_text, validator


def _to_int(value) -> int:
    if value is None or str(value).strip() == "":
        return 0
    return int(str(value).strip())


def _escape_like(keyword: str) -> str:
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class BookService:
    """Business logic for books."""

    def _query_books(self, sql: str, params=()) -> list[Book]:
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0) -> tuple[bool, str]:
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category) or None
        pub = clean_text(publisher) or None
        ptime = clean_text(publish_time) or None
        stock_text = "0" if num_storage in (None, "") else str(num_storage)
        checks = (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(ptime),
            validator.validate_non_negative_int(stock_text),
        )
        for ok, message in checks:
            if not ok:
                return False, message
        stock = int(clean_text(stock_text))
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, stock, stock),
            )
        except DatabaseError:
            return False, "Could not add the book due to a database error."
        log_operation("ADD_BOOK", auth_service.current_actor(), f"book_id={bid}, title={name}, stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id) -> Book | None:
        bid = clean_text(book_id)
        if not bid:
            return None
        books = self._query_books("SELECT * FROM book WHERE BookId = ?", (bid,))
        return books[0] if books else None

    def get_all_books(self) -> list[Book]:
        return self._query_books("SELECT * FROM book ORDER BY BookName, BookId")

    def count_books(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS total FROM book")[0]["total"])
        except DatabaseError:
            return 0

    def search_by_title(self, keyword) -> list[Book]:
        kw = clean_text(keyword)
        if not kw:
            return []
        return self._query_books(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName", (_escape_like(kw),)
        )

    def search_by_author(self, author) -> list[Book]:
        return self._query_books("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (clean_text(author),))

    def search_by_category(self, category) -> list[Book]:
        return self._query_books("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (clean_text(category),))

    def search_by_publisher(self, publisher) -> list[Book]:
        return self._query_books("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (clean_text(publisher),))

    def search_by_book_id(self, book_id) -> list[Book]:
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def update_book(self, book_id, book_name=None, author=None, category=None, publisher=None,
                    publish_time=None, num_storage=None) -> tuple[bool, str]:
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        updates: dict = {}
        if book_name is not None:
            value = clean_text(book_name)
            ok, message = validator.validate_book_name(value)
            if not ok:
                return False, message
            updates["BookName"] = value
        if author is not None:
            value = clean_text(author)
            ok, message = validator.validate_author(value)
            if not ok:
                return False, message
            updates["Auth"] = value
        if category is not None:
            value = clean_text(category)
            ok, message = validator.validate_category(value)
            if not ok:
                return False, message
            updates["Category"] = value or None
        if publisher is not None:
            value = clean_text(publisher)
            ok, message = validator.validate_publisher(value)
            if not ok:
                return False, message
            updates["Publisher"] = value or None
        if publish_time is not None:
            value = clean_text(publish_time)
            ok, message = validator.validate_optional_date(value)
            if not ok:
                return False, message
            updates["PublishTime"] = value or None
        stock_value = None
        if num_storage is not None:
            ok, message = validator.validate_non_negative_int(str(num_storage))
            if not ok:
                return False, message
            stock_value = _to_int(num_storage)
        if not updates and stock_value is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                if stock_value is not None:
                    delta = stock_value - row["NumStorage"]
                    new_available = row["NumCanBorrow"] + delta
                    if new_available < 0:
                        on_loan = row["NumStorage"] - row["NumCanBorrow"]
                        return False, f"Stock cannot be set below the {on_loan} copies currently on loan."
                    updates["NumStorage"] = stock_value
                    updates["NumCanBorrow"] = new_available
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), bid),
                )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_BOOK", auth_service.current_actor(),
                      f"book_id={bid}, fields={','.join(updates.keys())}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id) -> tuple[bool, str]:
        bid = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                count = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["c"]
                if count:
                    return False, (f"Book '{bid}' has {count} circulation record(s) and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_BOOK", auth_service.current_actor(), f"book_id={bid}, title={row['BookName']}")
        return True, f"Book '{row['BookName']}' (ID: {bid}) deleted successfully."

    def get_low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list[Book]:
        return self._query_books(
            "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,)
        )


book_service = BookService()
