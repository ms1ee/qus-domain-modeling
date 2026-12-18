"""Book catalogue service: CRUD, multi-condition search, status and inventory."""

from config import settings  # noqa: F401  (kept for configuration consistency)
from models.book import Book
from models.circulation_record import CirculationRecord
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _current_operator():
    from services.auth_service import auth_service
    user = auth_service.current_user
    return user.student_id if user is not None else None


def _optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Manages book records and inventory. Permission checks happen in menus."""

    COLUMN_MAP = {
        "book_name": "BookName",
        "auth": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
    }

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        ok, msg = validator.validate_book_name(book_name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_author(auth)
        if not ok:
            return False, msg
        ok, msg = validator.validate_category(category)
        if not ok:
            return False, msg
        ok, msg = validator.validate_publisher(publisher)
        if not ok:
            return False, msg
        pub_time = _optional(publish_time)
        if pub_time is not None:
            ok, msg = validator.validate_date(pub_time)
            if not ok:
                return False, msg
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()
        ok, msg = validator.validate_stock(stock_text)
        if not ok:
            return False, msg
        stock = int(stock_text)

        name = str(book_name).strip()
        bid = str(book_id).strip()
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "A book with this ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, str(auth).strip(), _optional(category), _optional(publisher), pub_time, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("book_add", _current_operator(), f"added book {bid} '{name}' stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        if book_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError as exc:
            log_error("book_list", str(exc))
            return []
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
        return int(rows[0]["cnt"])

    def update_book(self, book_id, **fields):
        """Update book fields. Supported keys: book_name, auth, category, publisher,
        publish_time, num_storage. Book ID cannot be changed."""
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return False, "Book ID cannot be empty."
        if not fields:
            return False, "No changes were provided."
        allowed = set(self.COLUMN_MAP) | {"num_storage"}
        unknown = set(fields) - allowed
        if unknown:
            return False, f"Unsupported field(s): {', '.join(sorted(unknown))}."

        parsed = {}
        for key, raw in fields.items():
            if key == "book_name":
                ok, msg = validator.validate_book_name(raw)
                value = "" if raw is None else str(raw).strip()
            elif key == "auth":
                ok, msg = validator.validate_author(raw)
                value = "" if raw is None else str(raw).strip()
            elif key == "category":
                ok, msg = validator.validate_category(raw)
                value = _optional(raw)
            elif key == "publisher":
                ok, msg = validator.validate_publisher(raw)
                value = _optional(raw)
            elif key == "publish_time":
                value = _optional(raw)
                ok, msg = (True, "") if value is None else validator.validate_date(value)
            else:
                text = "" if raw is None else str(raw).strip()
                ok, msg = validator.validate_stock(text)
                value = int(text) if ok else 0
            if not ok:
                return False, msg
            parsed[key] = value

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                assignments = []
                params = []
                for key, value in parsed.items():
                    if key == "num_storage":
                        new_total = value
                        on_loan = row["NumStorage"] - row["NumCanBorrow"]
                        if new_total < on_loan:
                            return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                        if new_total < row["NumBookinged"]:
                            return False, (
                                f"Stock cannot be lower than the {row['NumBookinged']} pending reservation(s)."
                            )
                        assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                        params.extend([new_total, new_total - on_loan])
                    else:
                        assignments.append(f"{self.COLUMN_MAP[key]} = ?")
                        params.append(value)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)

        updated = self.get_book_by_id(bid)
        if updated is None:
            return False, "Update could not be verified."
        log_operation("book_update", _current_operator(), f"updated book {bid}")
        return True, f"Book '{updated.book_name}' (ID: {bid}) information updated successfully."

    def delete_book(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                ).fetchone()["cnt"]
                if active:
                    return False, f"Cannot delete: {active} active loan(s) or reservation(s) exist for this book."
                title = row["BookName"]
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("book_delete", _current_operator(), f"deleted book {bid} '{title}'")
        return True, f"Book '{title}' (ID: {bid}) deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy (partial) match; the others are exact."""
        conditions = []
        params = []
        text = _optional(title)
        if text:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(text)}%")
        text = _optional(author)
        if text:
            conditions.append("Auth = ?")
            params.append(text)
        text = _optional(category)
        if text:
            conditions.append("Category = ?")
            params.append(text)
        text = _optional(book_id)
        if text:
            conditions.append("BookId = ?")
            params.append(text)
        text = _optional(publisher)
        if text:
            conditions.append("Publisher = ?")
            params.append(text)
        where = " AND ".join(conditions) if conditions else "1 = 1"
        try:
            rows = db_manager.execute_query(
                f"SELECT * FROM book WHERE {where} ORDER BY BookName, BookId", tuple(params)
            )
        except DatabaseError as exc:
            log_error("book_search", str(exc))
            return []
        return [Book.from_row(row) for row in rows]

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_book_id(self, book_id):
        return self.search_books(book_id=book_id)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def get_book_status(self, book_id):
        """Return book details with its circulation status, or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ur.*, u.Name AS UserName, b.BookName AS BookName FROM user_book ur "
                "JOIN user u ON u.StudentId = ur.StudentId JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime",
                (book.book_id,),
            )
            queue = db_manager.execute_query(
                "SELECT ur.*, u.Name AS UserName, b.BookName AS BookName FROM user_book ur "
                "JOIN user u ON u.StudentId = ur.StudentId JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 "
                "ORDER BY ur.BookingState",
                (book.book_id,),
            )
        except DatabaseError:
            return None
        on_loan = [CirculationRecord.from_row(row) for row in loans]
        reservations = [CirculationRecord.from_row(row) for row in queue]
        return {
            "book": book,
            "on_loan": on_loan,
            "reservations": reservations,
            "on_loan_count": len(on_loan),
            "queue_length": len(reservations),
        }


book_service = BookService()
