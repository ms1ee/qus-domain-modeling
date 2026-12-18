"""Book catalogue management: CRUD, multi-condition search, stock queries and status."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from utils.database import DatabaseError, OperationError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _operator() -> str:
    from services.auth_service import auth_service  # lazy import avoids a circular dependency
    user = auth_service.current_user
    return user.student_id if user else "system"


UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


class BookService:
    """Operations on book records and inventory."""

    @staticmethod
    def _query(sql: str, params=()) -> list:
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def count_books(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return int(rows[0]["c"]) if rows else 0

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        books = self._query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return books[0] if books else None

    def get_all_books(self) -> list:
        return self._query("SELECT * FROM book ORDER BY BookName, BookId")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0) -> tuple:
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        ptime = _clean(publish_time)
        stock_raw = 0 if num_storage in (None, "") else num_storage
        checks = [
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_date(ptime, allow_empty=True),
            validator.validate_stock(stock_raw),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        stock = validator.to_int(stock_raw)
        try:
            with db_manager.transaction() as tx:
                if tx.query("SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    raise OperationError(f"Book ID '{bid}' already exists.")
                tx.update(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat or None, pub or None, ptime or None, stock, stock),
                )
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Book could not be added because of a database error."
        log_operation("add_book", _operator(), f"Added book {bid} '{name}' with stock {stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, **changes) -> tuple:
        bid = _clean(book_id)
        updates = {}
        for key, value in changes.items():
            if key not in UPDATABLE_FIELDS:
                return False, f"Unknown field: {key}"
            if key == "book_name":
                ok, error = validator.validate_book_title(value)
            elif key == "auth":
                ok, error = validator.validate_author(value)
            elif key == "category":
                ok, error = validator.validate_category(value)
            elif key == "publisher":
                ok, error = validator.validate_publisher(value)
            elif key == "publish_time":
                ok, error = validator.validate_date(value, allow_empty=True)
            else:
                ok, error = validator.validate_stock(value)
            if not ok:
                return False, error
            if key == "num_storage":
                updates["NumStorage"] = validator.to_int(value)
            else:
                updates[UPDATABLE_FIELDS[key]] = _clean(value) or None
        if not updates:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise OperationError("Book not found.")
                book = rows[0]
                if "NumStorage" in updates:
                    new_storage = updates["NumStorage"]
                    booked = int(book["NumBookinged"] or 0)
                    if new_storage < booked:
                        raise OperationError(
                            f"Stock cannot be lower than the number of reservations ({booked})."
                        )
                    old_storage = int(book["NumStorage"] or 0)
                    old_available = int(book["NumCanBorrow"] or 0)
                    updates["NumCanBorrow"] = max(0, min(new_storage, old_available + new_storage - old_storage))
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                tx.update(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    list(updates.values()) + [bid],
                )
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_book", _operator(), f"Updated book {bid}: {', '.join(changes)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id) -> tuple:
        """Delete a book. Only books with no circulation records can be deleted."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    raise OperationError("Book not found.")
                records = int(tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)
                )[0]["c"])
                if records:
                    raise OperationError("This book has circulation records and cannot be deleted.")
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except OperationError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", _operator(), f"Deleted book {bid}")
        return True, f"Book {bid} deleted successfully."

    # ----- search ----------------------------------------------------------
    def search_by_title(self, keyword) -> list:
        text = _clean(keyword)
        if not text:
            return []
        return self._query("SELECT * FROM book WHERE BookName LIKE ? ORDER BY BookName", (f"%{text}%",))

    def search_by_author(self, author) -> list:
        text = _clean(author)
        if not text:
            return []
        return self._query("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (text,))

    def search_by_category(self, category) -> list:
        text = _clean(category)
        if not text:
            return []
        return self._query("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (text,))

    def search_by_book_id(self, book_id) -> list:
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher) -> list:
        text = _clean(publisher)
        if not text:
            return []
        return self._query("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (text,))

    def get_insufficient_stock(self, threshold: int = LOW_STOCK_THRESHOLD) -> list:
        return self._query("SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))

    def get_book_status(self, book_id) -> dict | None:
        """Return the book with its current borrowers and reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        borrowers = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book.book_id,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState AS QueueNumber, ub.BorrowTime AS ReserveDate "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book.book_id,),
        )
        return {"book": book, "borrowers": borrowers, "reservations": reservations}


book_service = BookService()
