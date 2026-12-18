"""Book catalogue service: CRUD, multi-condition search, stock and low-stock queries."""
from config.settings import LOW_STOCK_THRESHOLD
from models.entities import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."

# attribute -> (column, label, max length, required)
TEXT_FIELDS = {
    "book_name": ("BookName", "Book title", 30, True),
    "auth": ("Auth", "Author", 20, True),
    "category": ("Category", "Category", 10, False),
    "publisher": ("Publisher", "Publisher", 30, False),
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _clean(value)
    return text or None


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def _fetch(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        return Book.from_row(rows[0]) if rows else None

    def get_book_by_id(self, book_id):
        try:
            return self._fetch(_clean(book_id))
        except DatabaseError:
            return None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
            return int(rows[0]["cnt"]) if rows else 0
        except DatabaseError:
            return 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        ok, err = validator.validate_book_title(name)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        ok, err = validator.validate_author(author)
        if not ok:
            return False, err
        ok, err = validator.validate_category(category)
        if not ok:
            return False, err
        ok, err = validator.validate_publisher(publisher)
        if not ok:
            return False, err
        pub_date = _optional(publish_time)
        if pub_date is not None:
            ok, err = validator.validate_date(pub_date)
            if not ok:
                return False, err
        stock_raw = 0 if num_storage in (None, "") else num_storage
        ok, err = validator.validate_stock(stock_raw)
        if not ok:
            return False, err
        stock = int(str(stock_raw).strip())
        try:
            if self._fetch(bid) is not None:
                return False, f"Book ID {bid} already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, _optional(category), _optional(publisher), pub_date, stock, stock),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("add_book", auth_service.operator_id(), f"book_id={bid}, stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copy(ies)."

    def update_book(self, book_id, **fields):
        """Update any of: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = _clean(book_id)
        if not fields:
            return False, "No changes were provided."
        assignments = {}
        for key, value in fields.items():
            if key in TEXT_FIELDS:
                column, label, max_len, required = TEXT_FIELDS[key]
                ok, err = validator.validate_text(value, label, max_len, required)
                if not ok:
                    return False, err
                assignments[column] = _optional(value)
            elif key == "publish_time":
                ok, err = validator.validate_optional_date(value)
                if not ok:
                    return False, err
                assignments["PublishTime"] = _optional(value)
            elif key == "num_storage":
                ok, err = validator.validate_stock(value)
                if not ok:
                    return False, err
                assignments["NumStorage"] = int(str(value).strip())
            else:
                return False, f"Unknown field: {key}"
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book {bid} was not found."
                book = Book.from_row(rows[0])
                if "NumStorage" in assignments:
                    new_total = assignments["NumStorage"]
                    on_loan = book.num_storage - book.num_can_borrow
                    if new_total < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if new_total < book.num_booking:
                        return False, (f"Stock cannot be lower than the {book.num_booking} "
                                       "pending reservation(s).")
                    assignments["NumCanBorrow"] = new_total - on_loan
                set_clause = ", ".join(f"{col} = ?" for col in assignments)
                set_clause += ", UpdateTime = CURRENT_TIMESTAMP"
                db_manager.tx_update(
                    conn,
                    f"UPDATE book SET {set_clause} WHERE BookId = ?",
                    list(assignments.values()) + [bid],
                )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("update_book", auth_service.operator_id(), f"book_id={bid}, fields={list(fields)}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book (refused while copies are on loan). Returns (success, message)."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book {bid} was not found."
                title = rows[0]["BookName"]
                active = db_manager.tx_query(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )
                on_loan = int(active[0]["cnt"]) if active else 0
                if on_loan:
                    return False, f"Cannot delete: {on_loan} copy(ies) are currently on loan."
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.tx_update(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("delete_book", auth_service.operator_id(), f"book_id={bid}")
        return True, f"Book '{title}' (ID: {bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (conditions are combined with AND).

        title: fuzzy (partial) match; author/category/book_id/publisher: exact match.
        With no conditions, all books are returned.
        """
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(_clean(title))}%")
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
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Book details plus current borrowers and the reservation queue, or None."""
        bid = _clean(book_id)
        try:
            book = self._fetch(bid)
            if book is None:
                return None
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book "
                "WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState FROM user_book "
                "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
