"""Book management service: CRUD, multi-condition search, status and low-stock queries."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from models.user_book import UserBook
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager, query_in, update_in
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Provides book information management. Callers check administrator rights."""

    def get_book_by_id(self, book_id):
        if not book_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        except DatabaseError as exc:
            log_error("get_book_by_id", str(exc))
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError as exc:
            log_error("get_all_books", str(exc))
            return []
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")[0]["cnt"])
        except DatabaseError:
            return 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _clean(book_name) or ""
        bid = _clean(book_id) or ""
        author = _clean(auth) or ""
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)

        ok, msg = validator.validate_book_title(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_author(author)
        if not ok:
            return False, msg
        ok, msg = validator.validate_category(category)
        if not ok:
            return False, msg
        ok, msg = validator.validate_publisher(publisher)
        if not ok:
            return False, msg
        ok, msg = validator.validate_optional_date(publish_time)
        if not ok:
            return False, msg
        ok, msg = validator.validate_stock(num_storage)
        if not ok:
            return False, msg
        stock = validator.parse_int(num_storage)

        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, NumCanBorrow, NumBookinged) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("add_book", None, f"book {bid} '{name}' added with stock {stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies in stock."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book information. None keeps the current value; blank optional text clears it."""
        bid = (book_id or "").strip()
        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
        if publish_time is not None:
            ok, msg = validator.validate_optional_date(publish_time)
            if not ok:
                return False, msg
        new_stock = None
        if num_storage is not None:
            ok, msg = validator.validate_stock(num_storage)
            if not ok:
                return False, msg
            new_stock = validator.parse_int(num_storage)

        try:
            with db_manager.transaction() as conn:
                rows = query_in(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                book = Book.from_row(rows[0])

                name = book.book_name if book_name is None else book_name.strip()
                author = book.auth if auth is None else auth.strip()
                cat = book.category if category is None else _clean(category)
                pub = book.publisher if publisher is None else _clean(publisher)
                pub_time = book.publish_time if publish_time is None else _clean(publish_time)

                storage = book.num_storage
                available = book.num_can_borrow
                if new_stock is not None:
                    delta = new_stock - book.num_storage
                    available = book.num_can_borrow + delta
                    storage = new_stock
                    if available < 0:
                        raise BusinessError("Stock cannot be reduced below the number of copies currently borrowed.")

                update_in(
                    conn,
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, PublishTime = ?, "
                    "NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (name, author, cat, pub, pub_time, storage, available, bid),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("update_book", None, f"book {bid} information updated")
        return True, f"Book '{bid}' information has been updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Books with copies on loan cannot be deleted."""
        bid = (book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                rows = query_in(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                title = rows[0]["BookName"]
                active = query_in(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))[0]["cnt"]
                if active:
                    raise BusinessError(f"Cannot delete: {active} copy/copies are currently on loan.")
                update_in(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                update_in(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("delete_book", None, f"book {bid} '{title}' deleted")
        return True, f"Book '{title}' (ID: {bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions = []
        params = []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_clean(title))}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))

        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError as exc:
            log_error("search_books", str(exc))
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Return book details with active loans, the reservation queue and total loan count."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ur.*, u.Name AS UserName, b.BookName AS BookName FROM user_book ur "
                "JOIN user u ON u.StudentId = ur.StudentId JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId",
                (book.book_id,),
            )
            queue = db_manager.execute_query(
                "SELECT ur.*, u.Name AS UserName, b.BookName AS BookName FROM user_book ur "
                "JOIN user u ON u.StudentId = ur.StudentId JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 ORDER BY ur.BookingState",
                (book.book_id,),
            )
            total = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR ReturnTime IS NOT NULL)",
                (book.book_id,),
            )[0]["cnt"]
        except DatabaseError as exc:
            log_error("get_book_status", str(exc))
            return None
        return {
            "book": book,
            "active_loans": [UserBook.from_row(row) for row in loans],
            "reservations": [UserBook.from_row(row) for row in queue],
            "total_loans": int(total),
        }

    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,)
            )
        except DatabaseError as exc:
            log_error("low_stock_books", str(exc))
            return []
        return [Book.from_row(row) for row in rows]


book_service = BookService()
