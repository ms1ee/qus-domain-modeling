"""Book catalogue services: CRUD, multi-condition search and inventory bookkeeping."""

from models.entities import Book
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.database import DB_ERRORS, BusinessRuleError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, parse_non_negative_int, validator

_UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
}


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book management. Permission checks happen in the menus."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category)
        pub = clean_text(publisher)
        pub_time = clean_text(publish_time)
        for ok, message in (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_time),
        ):
            if not ok:
                return False, message
        if num_storage is None:
            num_storage = 0
        stock = parse_non_negative_int(num_storage)
        if stock is None:
            return False, "Stock quantity must be a non-negative integer."
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat or None, pub or None, pub_time or None, stock, stock),
            )
        except DB_ERRORS as exc:
            log_error("add_book", str(exc))
            return False, "Adding the book failed because of a database error."
        log_operation("add_book", auth_service.operator_id(), f"book={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def count_books(self) -> int:
        return int(db_manager.execute_query("SELECT COUNT(*) AS total FROM book")[0]["total"])

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches.

        All supplied conditions are combined with AND. With no conditions, all books are returned.
        """
        clauses = []
        params = []
        keyword = clean_text(title)
        if keyword:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(keyword)}%")
        for column, value in (
            ("Auth", author),
            ("Category", category),
            ("BookId", book_id),
            ("Publisher", publisher),
        ):
            text = clean_text(value)
            if text:
                clauses.append(f"{column} = ?")
                params.append(text)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def update_book(self, book_id, **fields):
        """Update book fields. Accepted keys: book_name, author, category, publisher, publish_time, num_storage.

        Changing num_storage adjusts the available quantity so that copies on loan are preserved.
        """
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        updates = {}
        for key, value in fields.items():
            if value is None:
                continue
            if key == "num_storage":
                continue
            if key not in _UPDATABLE_COLUMNS:
                return False, f"Unknown field '{key}'."
            text = clean_text(value)
            if key == "book_name":
                ok, message = validator.validate_book_name(text)
            elif key == "author":
                ok, message = validator.validate_author(text)
            elif key == "category":
                ok, message = validator.validate_category(text)
            elif key == "publisher":
                ok, message = validator.validate_publisher(text)
            else:
                ok, message = validator.validate_optional_date(text)
            if not ok:
                return False, message
            updates[_UPDATABLE_COLUMNS[key]] = text or None
        new_stock = None
        if fields.get("num_storage") is not None:
            new_stock = parse_non_negative_int(fields["num_storage"])
            if new_stock is None:
                return False, "Stock quantity must be a non-negative integer."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                if new_stock is not None:
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_stock < on_loan:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than {on_loan}, the number of copies currently on loan."
                        )
                    if new_stock < row["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than {row['NumBookinged']}, the number of reservations."
                        )
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = new_stock - on_loan
                if not updates:
                    raise BusinessRuleError("Nothing to update.")
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), bid),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("update_book", str(exc))
            return False, "Update failed because of a database error."
        log_operation("update_book", auth_service.operator_id(), f"book={bid} fields={sorted(updates)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan or reservations exist."""
        bid = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                on_loan = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["total"]
                if on_loan:
                    raise BusinessRuleError(f"{on_loan} copy/copies of this book are on loan and cannot be deleted.")
                queued = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                ).fetchone()["total"]
                if queued:
                    raise BusinessRuleError("This book has pending reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", auth_service.operator_id(), f"book={bid}")
        return True, f"Book '{bid}' has been deleted."

    def get_book_status(self, book_id):
        """Return book details with current loans and the reservation queue, or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        return {
            "book": book,
            "loans": borrow_service.get_book_loans(book.book_id),
            "queue": borrow_service.get_book_queue(book.book_id),
        }


book_service = BookService()
