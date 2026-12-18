"""Book catalogue service: CRUD, multi-condition search and status queries."""
from models.book import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _operator() -> str:
    user = auth_service.current_user
    return user.student_id if user else "system"


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business operations on the book table."""

    def _fetch_book(self, book_id: str) -> Book | None:
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        return Book.from_row(rows[0]) if rows else None

    def get_book_by_id(self, book_id) -> Book | None:
        try:
            return self._fetch_book(_clean(book_id))
        except DatabaseError:
            return None

    def get_all_books(self) -> list[Book]:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0) -> tuple[bool, str]:
        """Add a book with all 7 information items. Returns (success, message)."""
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category) or None
        publisher = _clean(publisher) or None
        publish_time = _clean(publish_time) or None
        quantity_text = _clean(num_storage) or "0"

        for valid, message in (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_date(publish_time, required=False),
            validator.validate_quantity(quantity_text),
        ):
            if not valid:
                return False, message
        quantity = int(quantity_text)

        try:
            if self._fetch_book(book_id) is not None:
                return False, f"Book ID '{book_id}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, quantity, quantity),
            )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("book_add", _operator(), f"Added book {book_id} '{book_name}' with {quantity} copies")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {quantity} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None) -> tuple[bool, str]:
        """Update the provided fields (None means keep). num_storage is the total copy count."""
        book_id = _clean(book_id)
        changes: dict = {}
        checks = [
            ("BookName", book_name, validator.validate_book_name, False),
            ("Auth", auth, validator.validate_author, False),
            ("Category", category, validator.validate_category, True),
            ("Publisher", publisher, validator.validate_publisher, True),
            ("PublishTime", publish_time, lambda v: validator.validate_date(v, required=False), True),
        ]
        for column, raw, check, optional in checks:
            if raw is None:
                continue
            text = _clean(raw)
            if text == "" and not optional:
                return False, f"{column} cannot be empty."
            valid, message = check(text)
            if not valid:
                return False, message
            changes[column] = text or None

        new_total = None
        if num_storage is not None:
            text = _clean(num_storage)
            valid, message = validator.validate_quantity(text)
            if not valid:
                return False, message
            new_total = int(text)

        if not changes and new_total is None:
            return False, "No changes were provided."

        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    return False, "Book not found."
                row = rows[0]
                stock = int(row["NumStorage"] or 0)
                available = int(row["NumCanBorrow"] or 0)
                reserved = int(row["NumBookinged"] or 0)
                if new_total is not None:
                    on_loan = stock - available
                    if new_total < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                    if new_total < reserved:
                        return False, f"Stock cannot be lower than the {reserved} active reservations."
                    changes["NumStorage"] = new_total
                    changes["NumCanBorrow"] = new_total - on_loan
                assignments = [f"{column} = ?" for column in changes] + ["UpdateTime = CURRENT_TIMESTAMP"]
                params = list(changes.values()) + [book_id]
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("book_update", _operator(), f"Updated book {book_id}: {sorted(changes)}")
        return True, f"Book '{book_id}' updated successfully."

    def has_circulation_records(self, book_id) -> bool:
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ?", (_clean(book_id),))
        return bool(rows and rows[0]["total"])

    def delete_book(self, book_id) -> tuple[bool, str]:
        """Delete a book that has no circulation records. No prompt (the menu confirms)."""
        book_id = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    return False, "Book not found."
                title = rows[0]["BookName"]
                count = conn.execute("SELECT COUNT(*) FROM user_book WHERE BookId = ?",
                                     (book_id,)).fetchone()[0]
                if count:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("book_delete", _operator(), f"Deleted book {book_id} '{title}'")
        return True, f"Book '{title}' (ID: {book_id}) deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None,
                     publisher=None) -> list[Book]:
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        clauses, params = [], []
        if _clean(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_clean(title))}%")
        if _clean(author):
            clauses.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            clauses.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            clauses.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            clauses.append("Publisher = ?")
            params.append(_clean(publisher))
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_by_title(self, keyword) -> list[Book]:
        return self.search_books(title=keyword)

    def search_by_author(self, author) -> list[Book]:
        return self.search_books(author=author)

    def search_by_category(self, category) -> list[Book]:
        return self.search_books(category=category)

    def search_by_book_id(self, book_id) -> list[Book]:
        return self.search_books(book_id=book_id)

    def search_by_publisher(self, publisher) -> list[Book]:
        return self.search_books(publisher=publisher)

    def get_book_status(self, book_id) -> dict | None:
        """Detailed book information plus its circulation status."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            active = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 1",
                (book.book_id,))[0]["total"]
            queue = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                "AND BookingState > 0", (book.book_id,))[0]["total"]
            returned = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                "AND BookingState = 0", (book.book_id,))[0]["total"]
        except DatabaseError:
            return None
        return {"book": book, "active_loans": int(active), "reservations": int(queue),
                "returned_records": int(returned)}


book_service = BookService()
