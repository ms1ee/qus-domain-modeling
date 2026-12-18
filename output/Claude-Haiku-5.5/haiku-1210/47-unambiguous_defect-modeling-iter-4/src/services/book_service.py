"""Book catalogue management: CRUD, search, status and inventory maintenance."""
from models.entities import Book
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

_DB_FAILURE = "The operation failed because of a database error. Please try again."

UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
}


def current_actor() -> str:
    """Return the logged-in user's ID for audit logs (lazy import avoids a circular dependency)."""
    from services.auth_service import auth_service
    return auth_service.actor_id()


def remove_reservation_in_conn(conn, student_id, book_id):
    """Remove a reservation inside an open transaction and shift the queue.

    Returns the removed queue position, or None if the user had no reservation.
    """
    row = conn.execute(
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
    ).fetchone()
    if row is None or int(row["BookingState"] or 0) <= 0:
        return None
    position = int(row["BookingState"])
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )
    return position


def _like_escape(text: str) -> str:
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _parse_stock(value) -> int:
    return int(str(0 if value in (None, "") else value).strip())


def _validate_field(field, value):
    if field == "book_name":
        return validator.validate_book_name(value)
    if field == "auth":
        return validator.validate_author(value)
    if field == "category":
        return validator.validate_category(value)
    if field == "publisher":
        return validator.validate_publisher(value)
    if field == "publish_time":
        return (True, "") if value in (None, "") else validator.validate_date(value)
    if field == "num_storage":
        return validator.validate_stock(value)
    return False, f"Unknown field '{field}'."


def _normalize(field, value):
    if field == "num_storage":
        return int(str(value).strip())
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class BookService:
    def get_book_by_id(self, book_id):
        bid = (book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        clauses, params = [], []
        if title and title.strip():
            clauses.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{_like_escape(title.strip())}%")
        if author and author.strip():
            clauses.append("Auth = ?")
            params.append(author.strip())
        if category and category.strip():
            clauses.append("Category = ?")
            params.append(category.strip())
        if book_id and book_id.strip():
            clauses.append("BookId = ?")
            params.append(book_id.strip())
        if publisher and publisher.strip():
            clauses.append("Publisher = ?")
            params.append(publisher.strip())
        where = " AND ".join(clauses) if clauses else "1 = 1"
        rows = db_manager.execute_query(f"SELECT * FROM book WHERE {where} ORDER BY BookName, BookId", tuple(params))
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = (book_name or "").strip()
        bid = (book_id or "").strip()
        author = (auth or "").strip()
        cat = (category or "").strip() or None
        pub = (publisher or "").strip() or None
        pt = None if publish_time in (None, "") else str(publish_time).strip()
        stock_raw = 0 if num_storage in (None, "") else num_storage

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat or ""),
            validator.validate_publisher(pub or ""),
            validator.validate_stock(stock_raw),
        ]
        if pt:
            checks.append(validator.validate_date(pt))
        for ok, error in checks:
            if not ok:
                return False, error
        stock = _parse_stock(stock_raw)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists. Use 'Update book' to change its information."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, pt, stock, stock),
            )
        except DatabaseError:
            return False, _DB_FAILURE
        log_operation("add_book", current_actor(), f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' ({bid}) added with {stock} copies."

    def update_book(self, book_id, **changes):
        """Update fields. Accepted keys: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = (book_id or "").strip()
        allowed = set(UPDATABLE_COLUMNS) | {"num_storage"}
        unknown = set(changes) - allowed
        if unknown:
            return False, f"Unknown field(s): {', '.join(sorted(unknown))}."
        for field, value in changes.items():
            if value is None:
                continue
            ok, error = _validate_field(field, value)
            if not ok:
                return False, error
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                assignments, params = [], []
                for field, value in changes.items():
                    if value is None:
                        continue
                    if field == "num_storage":
                        new_total = _parse_stock(value)
                        on_loan = int(row["NumStorage"] or 0) - int(row["NumCanBorrow"] or 0)
                        if new_total < on_loan:
                            raise BusinessRuleError(
                                f"Cannot reduce stock below the {on_loan} copy(ies) currently on loan."
                            )
                        if new_total < int(row["NumBookinged"] or 0):
                            raise BusinessRuleError("Stock cannot be lower than the number of pending reservations.")
                        assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                        params += [new_total, new_total - on_loan]
                    else:
                        assignments.append(f"{UPDATABLE_COLUMNS[field]} = ?")
                        params.append(_normalize(field, value))
                if not assignments:
                    raise BusinessRuleError("No changes were provided.")
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params + [bid]))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, _DB_FAILURE
        log_operation("update_book", current_actor(), f"book_id={bid} changes={sorted(changes)}")
        return True, "Book information updated successfully. Changes are saved."

    def delete_book(self, book_id):
        bid = (book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["total"]
                if active:
                    raise BusinessRuleError(f"Cannot delete: {active} copy(ies) are currently on loan.")
                queued = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                ).fetchone()["total"]
                if queued:
                    raise BusinessRuleError(f"Cannot delete: {queued} reservation(s) are pending in the queue.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
                title = row["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, _DB_FAILURE
        log_operation("delete_book", current_actor(), f"book_id={bid} title={title}")
        return True, f"Book '{title}' ({bid}) has been deleted."

    def get_book_status(self, book_id):
        """Return {'book', 'loans', 'queue'} for a book, or None if it does not exist."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name AS UserName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book.bookId,),
        )
        queue = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name AS UserName, ub.BookingState FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book.bookId,),
        )
        return {"book": book, "loans": loans, "queue": queue}


book_service = BookService()
