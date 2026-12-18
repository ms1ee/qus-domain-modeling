"""Book management service: CRUD operations, searches and inventory maintenance."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, query_rows, scalar
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _clean(value)
    return text if text else None


def _like_escape(text):
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


class BookService:
    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_book_by_id(self, book_id):
        """Return the unique book matching book_id, or None."""
        bid = _clean(book_id)
        if not bid:
            return None
        rows = self._query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return self._query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_by_title(self, keyword):
        """Fuzzy search: all books whose title contains the keyword."""
        kw = _clean(keyword)
        if not kw:
            return []
        return self._query("SELECT * FROM book WHERE BookName LIKE ? ESCAPE '!' ORDER BY BookName",
                           (f"%{_like_escape(kw)}%",))

    def search_by_author(self, author):
        """Exact (case-insensitive) author search."""
        name = _clean(author)
        if not name:
            return []
        return self._query("SELECT * FROM book WHERE Auth COLLATE NOCASE = ? ORDER BY BookName", (name,))

    def search_by_category(self, category):
        """Filter by category."""
        cat = _clean(category)
        if not cat:
            return []
        return self._query("SELECT * FROM book WHERE Category COLLATE NOCASE = ? ORDER BY BookName", (cat,))

    def search_by_book_id(self, book_id):
        """Exact book ID search; returns at most one book."""
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher):
        """Exact (case-insensitive) publisher search."""
        pub = _clean(publisher)
        if not pub:
            return []
        return self._query("SELECT * FROM book WHERE Publisher COLLATE NOCASE = ? ORDER BY BookName", (pub,))

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a new book. Duplicate book IDs are rejected. Returns (bool, str)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _optional(category)
        pub = _optional(publisher)
        pub_time = _optional(publish_time)
        storage_text = _clean(0 if num_storage is None else num_storage)

        checks = [
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_non_negative_int(storage_text, "Stock quantity"),
        ]
        if cat is not None:
            checks.append(validator.validate_category(cat))
        if pub is not None:
            checks.append(validator.validate_publisher(pub))
        if pub_time is not None:
            checks.append(validator.validate_date(pub_time))
        for ok, message in checks:
            if not ok:
                return False, message
        storage = int(storage_text)

        try:
            with db_manager.transaction() as conn:
                exists = scalar(conn, "SELECT COUNT(*) FROM book WHERE BookId = ?", (bid,))
                if exists:
                    return False, (f"Book ID {bid} already exists. Use 'Update book' "
                                   f"to modify the existing record.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pub_time, storage, storage))
        except DatabaseError:
            return False, "Adding the book failed due to a database error."
        log_operation("ADD_BOOK", auth_service.actor_id(), f"Book {bid} '{name}' added (stock {storage})")
        return True, f"Book '{name}' ({bid}) added successfully with {storage} copy(ies)."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged. Returns (bool, str)."""
        bid = _clean(book_id)
        changes = {}
        if book_name is not None:
            ok, message = validator.validate_book_title(book_name)
            if not ok:
                return False, message
            changes["BookName"] = _clean(book_name)
        if auth is not None:
            ok, message = validator.validate_author(auth)
            if not ok:
                return False, message
            changes["Auth"] = _clean(auth)
        if category is not None:
            cat = _optional(category)
            if cat is not None:
                ok, message = validator.validate_category(cat)
                if not ok:
                    return False, message
            changes["Category"] = cat
        if publisher is not None:
            pub = _optional(publisher)
            if pub is not None:
                ok, message = validator.validate_publisher(pub)
                if not ok:
                    return False, message
            changes["Publisher"] = pub
        if publish_time is not None:
            pub_time = _optional(publish_time)
            if pub_time is not None:
                ok, message = validator.validate_date(pub_time)
                if not ok:
                    return False, message
            changes["PublishTime"] = pub_time
        new_storage = None
        if num_storage is not None:
            ok, message = validator.validate_non_negative_int(num_storage, "Stock quantity")
            if not ok:
                return False, message
            new_storage = int(num_storage)
        if not changes and new_storage is None:
            return False, "No changes were specified."

        try:
            with db_manager.transaction() as conn:
                rows = query_rows(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                book = rows[0]
                if new_storage is not None:
                    on_loan = scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1",
                                     (bid,))
                    if new_storage < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if new_storage < book["NumBookinged"]:
                        return False, (f"Stock cannot be lower than the {book['NumBookinged']} "
                                       f"active reservation(s).")
                    changes["NumStorage"] = new_storage
                    changes["NumCanBorrow"] = new_storage - on_loan
                assignments = ", ".join(f"{column} = ?" for column in changes)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*changes.values(), bid))
        except DatabaseError:
            return False, "Update failed due to a database error; no changes were saved."
        log_operation("UPDATE_BOOK", auth_service.actor_id(), f"Book {bid} updated")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no active loans or reservations. Returns (bool, str)."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = query_rows(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                title = rows[0]["BookName"]
                active = scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,))
                if active:
                    return False, (f"Cannot delete '{title}': {active} copy(ies) are on loan or have "
                                   f"pending reservations.")
                conn.execute("DELETE FROM borrow_history WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error; no data was removed."
        log_operation("DELETE_BOOK", auth_service.actor_id(), f"Book {bid} '{title}' deleted")
        return True, f"Book '{title}' ({bid}) has been deleted."


book_service = BookService()
