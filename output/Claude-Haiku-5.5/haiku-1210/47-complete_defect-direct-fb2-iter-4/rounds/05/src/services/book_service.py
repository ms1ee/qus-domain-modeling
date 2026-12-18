"""Book catalogue services: CRUD operations, multi-condition search and stock queries."""
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        book_name = _clean(book_name) or ""
        book_id = _clean(book_id) or ""
        auth = _clean(auth) or ""
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()
        checks = (
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(stock_text),
        )
        for ok, message in checks:
            if not ok:
                return False, message
        stock = int(stock_text)
        try:
            if self.get_book_by_id(book_id) is not None:
                return False, "A book with this ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("ADD_BOOK", auth_service.current_student_id(), f"book={book_id} stock={stock}")
        return True, f"Book '{book_name}' (ID {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        cleaned = _clean(book_id)
        if cleaned is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (cleaned,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    @staticmethod
    def _prepare_field(key, value):
        text = str(value).strip()
        if key == "title":
            ok, message = validator.validate_book_title(text)
            column, prepared = "BookName", text
        elif key == "author":
            ok, message = validator.validate_author(text)
            column, prepared = "Auth", text
        elif key == "category":
            ok, message = validator.validate_category(text)
            column, prepared = "Category", _clean(text)
        elif key == "publisher":
            ok, message = validator.validate_publisher(text)
            column, prepared = "Publisher", _clean(text)
        elif key == "publish_time":
            ok, message = validator.validate_optional_date(text)
            column, prepared = "PublishTime", _clean(text)
        elif key == "num_storage":
            ok, message = validator.validate_non_negative_int(text)
            column, prepared = "NumStorage", (int(text) if ok else None)
        else:
            raise BusinessRuleError(f"Unknown field: {key}")
        if not ok:
            raise BusinessRuleError(message)
        return column, prepared

    def update_book(self, book_id, **fields):
        """Update one or more fields: title, author, category, publisher, publish_time, num_storage."""
        book_id = _clean(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                assignments, params = [], []
                for key, value in fields.items():
                    if value is None:
                        continue
                    column, prepared = self._prepare_field(key, value)
                    if column == "NumStorage":
                        if prepared < row["NumBookinged"]:
                            raise BusinessRuleError(
                                f"Stock cannot be lower than the {row['NumBookinged']} pending reservation(s)."
                            )
                        # Stock and available quantity are kept consistent (both equal the shelf count)
                        assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                        params.extend([prepared, prepared])
                    else:
                        assignments.append(f"{column} = ?")
                        params.append(prepared)
                if not assignments:
                    raise BusinessRuleError("No changes were provided.")
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(params + [book_id]),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("UPDATE_BOOK", auth_service.current_student_id(), f"book={book_id}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        book_id = _clean(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
                ).fetchone()["c"]
                if active:
                    raise BusinessRuleError(f"Cannot delete: {active} copy/copies are currently on loan.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (book_id,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
                name = row["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("DELETE_BOOK", auth_service.current_student_id(), f"book={book_id}")
        return True, f"Book '{name}' (ID {book_id}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy (partial match); other fields match exactly.

        Raises BusinessRuleError for invalid keywords and DatabaseError for database failures.
        """
        clauses, params = [], []
        title = _clean(title)
        if title:
            ok, message = validator.validate_search_keyword(title)
            if not ok:
                raise BusinessRuleError(message)
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(title)}%")
        exact_fields = (
            ("Auth", author),
            ("Category", category),
            ("BookId", book_id),
            ("Publisher", publisher),
        )
        for column, value in exact_fields:
            value = _clean(value)
            if value:
                ok, message = validator.validate_search_keyword(value)
                if not ok:
                    raise BusinessRuleError(message)
                clauses.append(f"{column} = ?")
                params.append(value)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, tuple(params))

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )


book_service = BookService()
