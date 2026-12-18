"""Book information management: CRUD, multi-condition search and inventory maintenance."""
from services.auth_service import auth_service
from services.circulation_utils import enrich_loan
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

GENERIC_DB_ERROR = "A database error occurred. Please try again."


def _text(value) -> str:
    return "" if value is None else str(value).strip()


class BookService:
    """CRUD operations and queries on the book table."""

    def _escape_like(self, text: str) -> str:
        return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        cat = _text(category)
        pub = _text(publisher)
        ptime = _text(publish_time)
        stock_raw = _text(num_storage) or "0"
        checks = (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(ptime),
            validator.validate_non_negative_int(stock_raw),
        )
        for ok, err in checks:
            if not ok:
                return False, err
        stock = int(stock_raw)
        try:
            with db_manager.transaction() as tx:
                if tx.query("SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessError("This book ID already exists. Use the update function to change it.")
                tx.update(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat or None, pub or None, ptime or None, stock, stock),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        log_operation("BOOK_ADD", auth_service.current_student_id(), f"book {bid} '{name}' stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) was added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self) -> list:
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = _text(book_id)
        updates = {}
        if book_name is not None:
            ok, err = validator.validate_book_title(book_name)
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
        new_total = None
        if num_storage is not None:
            ok, err = validator.validate_non_negative_int(num_storage)
            if not ok:
                return False, err
            new_total = int(_text(num_storage))
        if not updates and new_total is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                current = rows[0]
                if new_total is not None:
                    if new_total < int(current["NumBookinged"] or 0):
                        raise BusinessError("Stock cannot be lower than the number of active reservations.")
                    on_loan = int(current["NumStorage"] or 0) - int(current["NumCanBorrow"] or 0)
                    new_available = new_total - on_loan
                    if new_available < 0:
                        raise BusinessError(f"Stock cannot be lower than {on_loan} (copies currently on loan).")
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_available
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                tx.update(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), bid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        log_operation("BOOK_UPDATE", auth_service.current_student_id(), f"book {bid}: {', '.join(updates)}")
        return True, f"Book {bid} was updated successfully."

    def delete_book(self, book_id):
        bid = _text(book_id)
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessError("Book not found.")
                on_loan = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )[0]["c"]
                if on_loan:
                    raise BusinessError(f"Cannot delete: {on_loan} copy(ies) are currently on loan.")
                reserved = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                )[0]["c"]
                if reserved:
                    raise BusinessError(f"Cannot delete: {reserved} reservation(s) are waiting for this book.")
                tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        log_operation("BOOK_DELETE", auth_service.current_student_id(), f"book {bid} deleted")
        return True, f"Book {bid} was deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list:
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions = []
        params = []
        keyword = _text(title)
        if keyword:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{self._escape_like(keyword)}%")
        for column, value in (("Auth", author), ("Category", category), ("BookId", book_id), ("Publisher", publisher)):
            text = _text(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        if not conditions:
            return []
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Return book details, current loans and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState, ub.StudentId, u.Name FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        return {
            "book": book,
            "loans": [enrich_loan(row) for row in loans],
            "reservations": reservations,
        }


book_service = BookService()
