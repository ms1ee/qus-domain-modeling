"""Book catalogue management: CRUD, multi-condition search and status queries."""
from config import settings
from models.entities import Book, LoanRecord, LOAN_SELECT_SQL
from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _pick(new_value, old_value):
    """Return the new value if provided (non-empty), otherwise keep the old value."""
    if new_value is None or str(new_value).strip() == "":
        return old_value
    return str(new_value).strip()


def _like_pattern(keyword):
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _actor():
    user = auth_service.current_user
    return user.student_id if user else "system"


class BookService:
    def __init__(self):
        self.db = db_manager

    # ----- create ----------------------------------------------------------
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        ptime = _clean(publish_time)
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()
        for ok, message in (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(ptime),
            validator.validate_non_negative_int(stock_text, "Stock quantity"),
        ):
            if not ok:
                return False, message
        stock = int(stock_text)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            self.db.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", _actor(), f"book={bid}; title={name}; stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with stock {stock}."

    # ----- read ------------------------------------------------------------
    def get_book_by_id(self, book_id):
        rows = self.db.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = self.db.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        return int(self.db.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"])

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions = []
        params = []
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(_like_pattern(title))
        if author:
            conditions.append("Auth = ?")
            params.append(author)
        if category:
            conditions.append("Category = ?")
            params.append(category)
        if book_id:
            conditions.append("BookId = ?")
            params.append(book_id)
        if publisher:
            conditions.append("Publisher = ?")
            params.append(publisher)
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in self.db.execute_query(sql, params)]

    def search_by_title(self, keyword):
        return self.search_books(title=keyword) if keyword else []

    def search_by_author(self, author):
        return self.search_books(author=author) if author else []

    def search_by_category(self, category):
        return self.search_books(category=category) if category else []

    def search_by_id(self, book_id):
        return self.search_books(book_id=book_id) if book_id else []

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher) if publisher else []

    def get_low_stock_books(self, threshold=settings.LOW_STOCK_THRESHOLD):
        rows = self.db.execute_query(
            "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Return the book together with its active loans and its reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return {"book": None, "loans": [], "reservations": []}
        rows = self.db.execute_query(
            LOAN_SELECT_SQL +
            " WHERE ub.BookId = ? AND (ub.BorrowState = 1 OR ub.BookingState > 0) "
            "ORDER BY ub.BookingState, ub.RecordId",
            (book_id,))
        loans = [LoanRecord.from_row(r) for r in rows if int(r["BorrowState"]) == 1]
        reservations = [LoanRecord.from_row(r) for r in rows if int(r["BorrowState"]) == 0]
        return {"book": book, "loans": loans, "reservations": reservations}

    # ----- update ----------------------------------------------------------
    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = (book_id or "").strip()
        checks = []
        if book_name not in (None, ""):
            checks.append(validator.validate_book_title(book_name))
        if auth not in (None, ""):
            checks.append(validator.validate_author(auth))
        if category not in (None, ""):
            checks.append(validator.validate_category(category))
        if publisher not in (None, ""):
            checks.append(validator.validate_publisher(publisher))
        if publish_time not in (None, ""):
            checks.append(validator.validate_date(publish_time))
        if num_storage not in (None, ""):
            checks.append(validator.validate_non_negative_int(num_storage, "Stock quantity"))
        for ok, message in checks:
            if not ok:
                return False, message
        try:
            with self.db.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                current = rows[0]
                old_stock = int(current["NumStorage"])
                new_can = int(current["NumCanBorrow"])
                if num_storage not in (None, ""):
                    new_stock = int(str(num_storage).strip())
                    delta = new_stock - old_stock
                    new_can = max(0, min(new_can + delta, new_stock))
                else:
                    new_stock = old_stock
                tx.update(
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, "
                    "PublishTime = ?, NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (_pick(book_name, current["BookName"]), _pick(auth, current["Auth"]),
                     _pick(category, current["Category"]), _pick(publisher, current["Publisher"]),
                     _pick(publish_time, current["PublishTime"]), new_stock, new_can, bid),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", _actor(), f"book={bid}")
        return True, "Book information updated successfully."

    # ----- delete ----------------------------------------------------------
    def delete_book(self, book_id):
        bid = (book_id or "").strip()
        try:
            with self.db.transaction() as tx:
                rows = tx.query("SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                active = int(tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,))[0]["c"])
                if active:
                    raise BusinessError(f"Cannot delete: {active} copy(ies) are currently on loan.")
                pending = int(tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,))[0]["c"])
                tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", _actor(), f"book={bid}; cancelled_reservations={pending}")
        note = f" {pending} pending reservation(s) were cancelled." if pending else ""
        return True, f"Book '{rows[0]['BookName']}' (ID: {bid}) deleted.{note}"


book_service = BookService()
