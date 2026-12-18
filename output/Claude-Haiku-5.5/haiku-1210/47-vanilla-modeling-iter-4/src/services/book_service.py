"""Book management: CRUD, multi-condition search and inventory maintenance."""
from models.book import Book
from services.auth_service import auth_service
from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_all, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


def renumber_queue(conn, book_id) -> None:
    """Re-assign consecutive reservation queue numbers (1..n) for a book."""
    rows = fetch_all(
        conn,
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY BookingState",
        (book_id,),
    )
    for position, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
            (position, row["StudentId"], book_id),
        )


class BookService:
    """Business operations on book records."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book after validation and uniqueness check. Returns (bool success, str message)."""
        book_name = clean_text(book_name)
        book_id = clean_text(book_id)
        auth = clean_text(auth)
        category = clean_text(category) or None
        publisher = clean_text(publisher) or None
        publish_time = clean_text(publish_time) or None

        for ok, msg in (
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category or ""),
            validator.validate_publisher(publisher or ""),
        ):
            if not ok:
                return False, msg
        if publish_time is not None:
            ok, msg = validator.validate_date(publish_time)
            if not ok:
                return False, msg
        ok, msg = validator.validate_stock(num_storage)
        if not ok:
            return False, msg
        stock = int(clean_text(num_storage))

        try:
            if self.get_book_by_id(book_id) is not None:
                return False, f"A book with ID '{book_id}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        except Exception as exc:
            log_error("add_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("add_book", auth_service.actor_id(), f"Added book {book_id} '{book_name}'")
        return True, f"Book '{book_name}' (ID: {book_id}) was added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the Book with this ID, or None."""
        book_id = clean_text(book_id)
        if not book_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        except Exception as exc:
            log_error("get_book_by_id", str(exc))
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except Exception as exc:
            log_error("get_all_books", str(exc))
            return []
        return [Book.from_row(r) for r in rows]

    def count_books(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS total FROM book")[0]["total"]
        except Exception as exc:
            log_error("count_books", str(exc))
            return 0

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None, publish_time=None):
        """Update selected fields. None keeps a field; an empty string clears an optional field.
        Returns (bool success, str message)."""
        book_id = clean_text(book_id)
        updates, params = [], []

        def add(column, value):
            updates.append(f"{column} = ?")
            params.append(value)

        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
            add("BookName", clean_text(book_name))
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            add("Auth", clean_text(auth))
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            add("Category", clean_text(category) or None)
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            add("Publisher", clean_text(publisher) or None)
        if publish_time is not None:
            if clean_text(publish_time) == "":
                add("PublishTime", None)
            else:
                ok, msg = validator.validate_date(publish_time)
                if not ok:
                    return False, msg
                add("PublishTime", clean_text(publish_time))
        if not updates:
            return False, "No changes were provided."

        params.append(book_id)
        try:
            if fetch_one_book(book_id) is None:
                return False, "Book not found."
            db_manager.execute_update(
                f"UPDATE book SET {', '.join(updates)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                tuple(params),
            )
        except Exception as exc:
            log_error("update_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("update_book", auth_service.actor_id(), f"Updated book {book_id}")
        return True, f"Book {book_id} was updated successfully. Changes are saved."

    def update_stock(self, book_id, new_total):
        """Change the total stock. Available copies are adjusted automatically.
        Returns (bool success, str message)."""
        book_id = clean_text(book_id)
        ok, msg = validator.validate_stock(new_total)
        if not ok:
            return False, msg
        new_total = int(clean_text(new_total))
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                borrowed = book["NumStorage"] - book["NumCanBorrow"]
                if new_total < borrowed:
                    return False, f"Stock cannot be lower than the {borrowed} copy(ies) currently on loan."
                if new_total < book["NumBookinged"]:
                    return False, "Stock cannot be lower than the current reservation count."
                new_available = new_total - borrowed
                conn.execute(
                    "UPDATE book SET NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (new_total, new_available, book_id),
                )
        except Exception as exc:
            log_error("update_stock", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("update_stock", auth_service.actor_id(), f"Book {book_id} stock set to {new_total}")
        return True, f"Stock of book {book_id} updated to {new_total} copies."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool success, str message)."""
        book_id = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                records = fetch_one(conn, "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ?", (book_id,))
                if records["total"] > 0:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except Exception as exc:
            log_error("delete_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("delete_book", auth_service.actor_id(), f"Deleted book {book_id}")
        return True, f"Book '{book['BookName']}' (ID: {book_id}) was deleted."

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None) -> list:
        """Multi-condition search (all supplied conditions must match).

        title: fuzzy partial match; author, category, publisher, book_id: exact match."""
        conditions, params = [], []
        title = clean_text(title)
        if title:
            escaped = title.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("Publisher", publisher), ("BookId", book_id)):
            value = clean_text(value)
            if value:
                conditions.append(f"{column} = ?")
                params.append(value)
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except Exception as exc:
            log_error("search_books", str(exc))
            return []
        return [Book.from_row(r) for r in rows]


def fetch_one_book(book_id):
    """Return the raw row for a book ID, or None (module-level helper)."""
    rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
    return rows[0] if rows else None


book_service = BookService()
