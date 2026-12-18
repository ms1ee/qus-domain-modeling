"""Book catalogue management: CRUD, search, status and inventory fields."""
from models.entities import Book
from services.auth_service import auth_service
from services.borrow_service import due_date_for, is_overdue
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_optional, clean_text, validator

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}
SEARCH_MODES = ("title", "author", "category", "id", "publisher")


class BookService:
    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, mode, keyword):
        """mode: title (fuzzy), author, category, id, publisher (exact)."""
        kw = clean_text(keyword)
        if not kw or mode not in SEARCH_MODES:
            return []
        try:
            if mode == "title":
                escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                rows = db_manager.execute_query(
                    "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
                    (f"%{escaped}%",),
                )
            else:
                column = {"author": "Auth", "category": "Category", "id": "BookId", "publisher": "Publisher"}[mode]
                rows = db_manager.execute_query(
                    f"SELECT * FROM book WHERE {column} = ? ORDER BY BookId", (kw,)
                )
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        category_v = clean_optional(category)
        publisher_v = clean_optional(publisher)
        publish_v = clean_optional(publish_time)
        stock_text = clean_text(num_storage) or "0"
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category_v or ""),
            validator.validate_publisher(publisher_v or ""),
            validator.validate_optional_date(publish_v or ""),
            validator.validate_non_negative_int(stock_text),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        stock = int(stock_text)
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, category_v, publisher_v, publish_v, stock, stock),
            )
        except DatabaseError:
            return False, "Could not add the book because of a database error."
        log_operation("ADD_BOOK", auth_service.operator_id(), f"book={bid} title={name}")
        return True, f"Book '{name}' ({bid}) was added with {stock} copies in stock."

    def update_book(self, book_id, **fields):
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        if not fields:
            return False, "No changes were provided."
        columns = {}
        for key, raw in fields.items():
            if key not in UPDATABLE_FIELDS:
                return False, f"Field '{key}' cannot be updated."
            if key == "book_name":
                ok, message = validator.validate_book_name(raw)
                value = clean_text(raw)
            elif key == "auth":
                ok, message = validator.validate_author(raw)
                value = clean_text(raw)
            elif key == "category":
                ok, message = validator.validate_category(raw)
                value = clean_optional(raw)
            elif key == "publisher":
                ok, message = validator.validate_publisher(raw)
                value = clean_optional(raw)
            elif key == "publish_time":
                ok, message = validator.validate_optional_date(raw)
                value = clean_optional(raw)
            else:
                ok, message = validator.validate_non_negative_int(raw)
                value = int(clean_text(raw)) if ok else None
            if not ok:
                return False, message
            columns[UPDATABLE_FIELDS[key]] = value
        try:
            with db_manager.transaction() as conn:
                current = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if current is None:
                    raise BusinessRuleError("Book not found.")
                if "NumStorage" in columns:
                    new_total = columns["NumStorage"]
                    loans = conn.execute(
                        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                    ).fetchone()["c"]
                    if new_total + loans < current["NumBookinged"]:
                        raise BusinessRuleError(
                            "Stock cannot be lowered below the current reservation count."
                        )
                    delta = new_total - current["NumStorage"]
                    columns["NumCanBorrow"] = max(0, min(current["NumCanBorrow"] + delta, new_total))
                assignments = ", ".join(f"{column} = ?" for column in columns)
                params = list(columns.values()) + [bid]
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    params,
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("UPDATE_BOOK", str(exc))
            return False, "Update failed because of a database error."
        log_operation("UPDATE_BOOK", auth_service.operator_id(), f"book={bid} fields={sorted(fields)}")
        return True, f"Book {bid} was modified successfully."

    def delete_book(self, book_id):
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                if active:
                    raise BusinessRuleError(f"Cannot delete: {active} copy(ies) are currently on loan.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_BOOK", auth_service.operator_id(), f"book={bid}")
        return True, f"Book {bid} and its circulation records were deleted."

    def get_book_status(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId AS student_id, u.Name AS student_name, ub.BorrowTime AS borrow_time "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book.book_id,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState AS queue_position, ub.StudentId AS student_id, u.Name AS student_name, "
                "ub.CreateTime AS reserved_on FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book.book_id,),
            )
            times = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (book.book_id,)
            )[0]["c"]
        except DatabaseError:
            return None
        for row in loans:
            row["due_date"] = due_date_for(row["borrow_time"])
            row["overdue"] = is_overdue(row["borrow_time"])
        return {"book": book, "loans": loans, "reservations": reservations, "times_circulated": times}


book_service = BookService()
