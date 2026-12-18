"""Book catalogue management: CRUD, multi-condition search, status and inventory rules."""
from services.auth_service import auth_service
from services.borrow_service import due_date_for, is_overdue
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_SELECT = (
    "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime FROM book"
)


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _failure(operation, exc):
    log_error(operation, str(exc))
    return False, "A database error occurred. Please try again later."


class BookService:
    """CRUD and search operations for books.

    Inventory model:
      NumStorage    - copies currently in stock (decreases on borrow, increases on return)
      NumCanBorrow  - copies available for loan (kept equal to NumStorage)
      NumBookinged  - reservations waiting in the queue
    """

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
        category = _clean_optional(category)
        publisher = _clean_optional(publisher)
        publish_time = _clean_optional(publish_time)
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
        if publish_time is not None:
            ok, msg = validator.validate_date(publish_time)
            if not ok:
                return False, msg
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()
        ok, msg = validator.validate_non_negative_int(stock_text, "Stock quantity")
        if not ok:
            return False, msg
        stock = int(stock_text)
        name = str(book_name).strip()
        bid = str(book_id).strip()
        author = str(auth).strip()
        try:
            with db_manager.transaction() as conn:
                if db_manager.query_on(conn, "SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID '{bid}' already exists."
                db_manager.update_on(
                    conn,
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, category, publisher, publish_time, stock, stock),
                )
        except DatabaseError as exc:
            return _failure("BOOK_ADD", exc)
        log_operation("BOOK_ADD", auth_service.current_user, f"Added book {bid}: {name}")
        return True, f"Book '{name}' (ID: {bid}) was added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _clean_optional(book_id)
        if bid is None:
            return None
        try:
            rows = db_manager.execute_query(BOOK_SELECT + " WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(BOOK_SELECT + " ORDER BY BookId")
        except DatabaseError:
            return []

    def count_books(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")[0]["cnt"]
        except DatabaseError:
            return 0

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a value; '' clears an optional field.

        num_storage is the total number of copies owned by the library.
        """
        bid = _clean_optional(book_id)
        if bid is None:
            return False, "Book ID is required."
        if book_name is not None:
            ok, msg = validator.validate_book_name(book_name)
            if not ok:
                return False, msg
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
        optional_updates = {}
        for field, value, validate in (
            ("Category", category, validator.validate_category),
            ("Publisher", publisher, validator.validate_publisher),
            ("PublishTime", publish_time, validator.validate_optional_date),
        ):
            if value is None:
                continue
            text = str(value).strip()
            if text == "":
                optional_updates[field] = None
                continue
            ok, msg = validate(text)
            if not ok:
                return False, msg
            optional_updates[field] = text
        new_total_text = None
        if num_storage is not None:
            new_total_text = str(num_storage).strip()
            ok, msg = validator.validate_non_negative_int(new_total_text, "Stock quantity")
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book ID '{bid}' was not found."
                current = rows[0]
                new_name = str(book_name).strip() if book_name is not None else current["BookName"]
                new_auth = str(auth).strip() if auth is not None else current["Auth"]
                new_category = optional_updates.get("Category", current["Category"])
                new_publisher = optional_updates.get("Publisher", current["Publisher"])
                new_publish = optional_updates.get("PublishTime", current["PublishTime"])
                loans = db_manager.query_on(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )[0]["cnt"]
                current_total = current["NumStorage"] + loans
                new_total = int(new_total_text) if new_total_text is not None else current_total
                if new_total < loans:
                    return False, f"Total stock cannot be lower than the {loans} copy(ies) currently on loan."
                if new_total < current["NumBookinged"]:
                    return False, (f"Total stock cannot be lower than the {current['NumBookinged']} "
                                   "pending reservation(s).")
                new_storage = new_total - loans
                db_manager.update_on(
                    conn,
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, PublishTime = ?, "
                    "NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_name, new_auth, new_category, new_publisher, new_publish,
                     new_storage, new_storage, bid),
                )
        except DatabaseError as exc:
            return _failure("BOOK_UPDATE", exc)
        log_operation("BOOK_UPDATE", auth_service.current_user, f"Updated book {bid}")
        return True, f"Book '{bid}' was updated successfully."

    def delete_book(self, book_id):
        bid = _clean_optional(book_id)
        if bid is None:
            return False, "Book ID is required."
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_on(conn, "SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID '{bid}' was not found."
                loans = db_manager.query_on(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )[0]["cnt"]
                if loans:
                    return False, f"Cannot delete: {loans} copy(ies) are currently on loan."
                reservations = db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                )[0]["cnt"]
                if reservations:
                    return False, f"Cannot delete: {reservations} reservation(s) are still pending."
                db_manager.update_on(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.update_on(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return _failure("BOOK_DELETE", exc)
        log_operation("BOOK_DELETE", auth_service.current_user, f"Deleted book {bid}")
        return True, f"Book '{bid}' was deleted."

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search (all given conditions are combined with AND).

        title: fuzzy (partial, case-insensitive) match
        author, category, publisher, book_id: exact match
        """
        conditions, params = [], []
        title_text = _clean_optional(title)
        if title_text:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title_text)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("Publisher", publisher), ("BookId", book_id)):
            text = _clean_optional(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        sql = BOOK_SELECT
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Book details plus current loans and reservation queue."""
        bid = _clean_optional(book_id)
        if bid is None:
            return None
        try:
            rows = db_manager.execute_query(BOOK_SELECT + " WHERE BookId = ?", (bid,))
            if not rows:
                return None
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
                "ORDER BY ub.BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        for loan in loans:
            loan["due_date"] = due_date_for(loan["BorrowTime"]).isoformat()
            loan["overdue"] = is_overdue(loan["BorrowTime"])
        return {"book": rows[0], "loans": loans, "reservations": reservations}


book_service = BookService()
