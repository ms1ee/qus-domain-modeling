"""Book management: CRUD, multi-condition search, inventory and status queries."""

from config.settings import LOW_STOCK_THRESHOLD
from models.entities import Book
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DB_ERROR_MESSAGE, DatabaseError, db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ]
        if _clean(publish_time) is not None:
            checks.append(validator.validate_date(publish_time))
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()
        checks.append(validator.validate_stock(stock_text))
        for ok, msg in checks:
            if not ok:
                return False, msg

        title = book_name.strip()
        bid = str(book_id).strip()
        author = auth.strip()
        cat = _clean(category)
        pub = _clean(publisher)
        pub_time = _clean(publish_time)
        stock = int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone():
                    raise BusinessRuleError(
                        f"Book ID '{bid}' already exists. Use 'Update book' to change its details or stock."
                    )
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (title, bid, author, cat, pub, pub_time, stock, stock),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("ADD_BOOK", auth_service.operator_id(), f"book={bid} title={title} stock={stock}")
        return True, f"Book '{title}' (ID {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = (book_id or "").strip()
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

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list:
        """Multi-condition search (all supplied conditions are combined with AND)."""
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{title.strip()}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(author.strip())
        if _clean(category):
            conditions.append("Category = ?")
            params.append(category.strip())
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(book_id.strip())
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(publisher.strip())
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = (book_id or "").strip()
        fields = {}
        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
            fields["BookName"] = book_name.strip()
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            fields["Auth"] = auth.strip()
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            fields["Category"] = _clean(category)
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            fields["Publisher"] = _clean(publisher)
        if publish_time is not None:
            if _clean(publish_time) is None:
                fields["PublishTime"] = None
            else:
                ok, msg = validator.validate_date(publish_time)
                if not ok:
                    return False, msg
                fields["PublishTime"] = publish_time.strip()
        new_total = None
        if num_storage is not None:
            text = str(num_storage).strip()
            ok, msg = validator.validate_stock(text)
            if not ok:
                return False, msg
            new_total = int(text)
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(
                    conn,
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                )
                if row is None:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                if new_total is not None:
                    on_loan = int(row["NumStorage"]) - int(row["NumCanBorrow"])
                    if new_total < on_loan:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                        )
                    if new_total < int(row["NumBookinged"]):
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {row['NumBookinged']} active reservation(s)."
                        )
                    fields["NumStorage"] = new_total
                    fields["NumCanBorrow"] = new_total - on_loan
                if not fields:
                    raise BusinessRuleError("No changes were provided.")
                assignments = ", ".join(f"{column} = ?" for column in fields)
                params = list(fields.values()) + [bid]
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    params,
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("UPDATE_BOOK", auth_service.operator_id(), f"book={bid} fields={list(fields)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        bid = (book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()[0]
                if active:
                    raise BusinessRuleError(f"Cannot delete: {active} copy(ies) are currently on loan.")
                queued = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                ).fetchone()[0]
                if queued:
                    raise BusinessRuleError(f"Cannot delete: {queued} active reservation(s) exist.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("DELETE_BOOK", auth_service.operator_id(), f"book={bid} title={row['BookName']}")
        return True, f"Book '{row['BookName']}' (ID {bid}) deleted."

    def get_book_status(self, book_id):
        """Return book details with current borrowers and the reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        from services.borrow_service import compute_due_date
        try:
            borrowers = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book.bookId,),
            )
            queue = db_manager.execute_query(
                "SELECT ub.BookingState, ub.StudentId, u.Name FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book.bookId,),
            )
        except DatabaseError:
            return None
        for row in borrowers:
            row["DueDate"] = compute_due_date(row["BorrowTime"])
        return {"book": book, "borrowers": borrowers, "queue": queue}

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD) -> list:
        """Books whose current (available) stock is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
                "WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName",
                (threshold,),
            )
        except DatabaseError as exc:
            log_error("LOW_STOCK", str(exc))
            return []


book_service = BookService()
