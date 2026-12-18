"""Book catalogue and inventory management."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean_text, first_error, validator

BOOK_SELECT_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)

# field key -> (column, is_fuzzy)
SEARCH_FIELDS = {
    "title": ("BookName", True),
    "author": ("Auth", False),
    "category": ("Category", False),
    "id": ("BookId", False),
    "publisher": ("Publisher", False),
}


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def _fetch_one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


class BookService:
    """Business operations on books and their inventory."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book. Returns (bool success, str message)."""
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        category = clean_text(category) or None
        publisher = clean_text(publisher) or None
        publish_time = clean_text(publish_time) or None
        error = first_error(
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(num_storage),
        )
        if error:
            return False, error
        stock = int(clean_text(num_storage))
        try:
            with db_manager.transaction() as conn:
                if _fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, f"A book with ID '{bid}' already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, category, publisher, publish_time, stock, stock),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", _actor(), f"added book '{bid}' ({name}) stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the book record or None."""
        bid = clean_text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_SELECT_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_SELECT_COLUMNS} FROM book ORDER BY BookName, BookId")

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields; None means unchanged, "" clears optional fields.

        Returns (bool success, str message).
        """
        bid = clean_text(book_id)
        updates = {}
        if book_name is not None:
            value = clean_text(book_name)
            ok, message = validator.validate_book_title(value)
            if not ok:
                return False, message
            updates["BookName"] = value
        if auth is not None:
            value = clean_text(auth)
            ok, message = validator.validate_author(value)
            if not ok:
                return False, message
            updates["Auth"] = value
        if category is not None:
            value = clean_text(category)
            ok, message = validator.validate_category(value)
            if not ok:
                return False, message
            updates["Category"] = value or None
        if publisher is not None:
            value = clean_text(publisher)
            ok, message = validator.validate_publisher(value)
            if not ok:
                return False, message
            updates["Publisher"] = value or None
        if publish_time is not None:
            value = clean_text(publish_time)
            ok, message = validator.validate_optional_date(value)
            if not ok:
                return False, message
            updates["PublishTime"] = value or None
        new_storage = None
        if num_storage is not None:
            ok, message = validator.validate_stock(num_storage)
            if not ok:
                return False, message
            new_storage = int(clean_text(num_storage))
        if not updates and new_storage is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                row = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    return False, f"Book '{bid}' not found."
                if new_storage is not None:
                    borrowed = row["NumStorage"] - row["NumCanBorrow"]
                    if new_storage < borrowed:
                        return False, f"Stock cannot be lower than the {borrowed} copies currently on loan."
                    if new_storage < row["NumBookinged"]:
                        return False, f"Stock cannot be lower than the {row['NumBookinged']} active reservations."
                    updates["NumStorage"] = new_storage
                    updates["NumCanBorrow"] = new_storage - borrowed
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(updates.values()) + (bid,),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", _actor(), f"updated book '{bid}' fields={list(updates)}")
        return True, f"Book '{bid}' information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, str)."""
        bid = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                if _fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                    return False, f"Book '{bid}' not found."
                count = _fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))["c"]
                if count:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", _actor(), f"deleted book '{bid}'")
        return True, f"Book '{bid}' deleted successfully."

    def search_books_multi(self, filters):
        """Search with several conditions combined by AND.

        filters: dict of field key (title/author/category/id/publisher) -> keyword.
        Title is a fuzzy (partial) match; other fields are exact matches.
        """
        clauses, params = [], []
        for field, keyword in (filters or {}).items():
            key = str(field).strip().lower()
            if key not in SEARCH_FIELDS:
                continue
            text = clean_text(keyword)
            if not text:
                continue
            column, fuzzy = SEARCH_FIELDS[key]
            if fuzzy:
                escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                clauses.append(f"{column} LIKE ? ESCAPE '\\'")
                params.append(f"%{escaped}%")
            else:
                clauses.append(f"{column} = ?")
                params.append(text)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT {BOOK_SELECT_COLUMNS} FROM book{where} ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def search_books(self, field, keyword):
        return self.search_books_multi({field: keyword})

    def get_book_status(self, book_id):
        """Return book details with its loans and reservations, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        records = db_manager.execute_query(
            "SELECT u.StudentId, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState "
            "FROM user_book u WHERE u.BookId = ? ORDER BY u.RecordId",
            (book["BookId"],),
        )
        active = [r for r in records if r["BorrowState"] == 1]
        reservations = sorted(
            [r for r in records if r["BorrowState"] == 0 and r["BookingState"] > 0],
            key=lambda r: r["BookingState"],
        )
        return {
            "book": book,
            "active_loans": active,
            "reservations": reservations,
            "total_records": len(records),
        }


book_service = BookService()
