"""Book catalogue management, search and inventory bookkeeping."""
from models.book import Book
from utils.database import DatabaseError, db_manager, fetch_all, fetch_scalar
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return None if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def _validate(self, book_name, book_id, auth, category, publisher, publish_time, num_storage):
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category or ""),
            validator.validate_publisher(publisher or ""),
            validator.validate_non_negative_int(str(num_storage)),
        ]
        if publish_time:
            checks.append(validator.validate_date(publish_time))
        for ok, error in checks:
            if not ok:
                return False, error
        return True, ""

    def get_book_by_id(self, book_id):
        if not book_id:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),)
            )
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches."""
        clauses, params = [], []
        if title:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title.strip())}%")
        if author:
            clauses.append("Auth = ?")
            params.append(author.strip())
        if category:
            clauses.append("Category = ?")
            params.append(category.strip())
        if book_id:
            clauses.append("BookId = ?")
            params.append(book_id.strip())
        if publisher:
            clauses.append("Publisher = ?")
            params.append(publisher.strip())
        where = " AND ".join(clauses) if clauses else "1 = 1"
        try:
            rows = db_manager.execute_query(
                f"SELECT * FROM book WHERE {where} ORDER BY BookName, BookId", params
            )
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        num_storage = 0 if num_storage in (None, "") else num_storage

        ok, error = self._validate(book_name, book_id, auth, category, publisher,
                                   publish_time, num_storage)
        if not ok:
            return False, error
        stock = int(str(num_storage).strip())

        try:
            with db_manager.transaction() as conn:
                if fetch_scalar(conn, "SELECT COUNT(*) FROM book WHERE BookId = ?", (book_id,)):
                    return False, f"Book ID '{book_id}' already exists. Duplicate IDs are rejected."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (book_name, book_id, auth, category or None, publisher or None,
                     publish_time or None, stock, stock),
                )
        except DatabaseError:
            return False, "The book could not be added because of a database error."

        log_operation("BOOK_ADD", None, f"book_id={book_id} title={book_name} stock={stock}")
        return True, f"Book '{book_name}' ({book_id}) added with {stock} copy(ies)."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """None keeps a field. For optional text fields an empty string clears the value."""
        book_id = _clean(book_id)
        updates = {}
        if book_name is not None:
            ok, error = validator.validate_book_title(book_name)
            if not ok:
                return False, error
            updates["BookName"] = _clean(book_name)
        if auth is not None:
            ok, error = validator.validate_author(auth)
            if not ok:
                return False, error
            updates["Auth"] = _clean(auth)
        if category is not None:
            ok, error = validator.validate_category(category)
            if not ok:
                return False, error
            updates["Category"] = _clean(category) or None
        if publisher is not None:
            ok, error = validator.validate_publisher(publisher)
            if not ok:
                return False, error
            updates["Publisher"] = _clean(publisher) or None
        if publish_time is not None:
            if _clean(publish_time):
                ok, error = validator.validate_date(publish_time)
                if not ok:
                    return False, error
                updates["PublishTime"] = _clean(publish_time)
            else:
                updates["PublishTime"] = None
        if num_storage is not None:
            ok, error = validator.validate_non_negative_int(str(num_storage))
            if not ok:
                return False, error
            stock = int(str(num_storage).strip())
            updates["NumStorage"] = stock
            updates["NumCanBorrow"] = stock
        if not updates:
            return False, "No changes were specified."

        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)):
                    return False, f"No book with ID '{book_id}'."
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    list(updates.values()) + [book_id],
                )
        except DatabaseError:
            return False, "The book could not be updated because of a database error."

        log_operation("BOOK_UPDATE", None, f"book_id={book_id} fields={list(updates)}")
        return True, f"Book '{book_id}' updated successfully."

    def delete_book(self, book_id):
        book_id = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)):
                    return False, f"No book with ID '{book_id}'."
                on_loan = fetch_scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (book_id,),
                )
                if on_loan:
                    return False, f"Cannot delete: {on_loan} copy(ies) are currently on loan."
                queued = fetch_scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0",
                    (book_id,),
                )
                if queued:
                    return False, f"Cannot delete: {queued} reader(s) are waiting in the reservation queue."
                history = fetch_scalar(
                    conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ?", (book_id,)
                )
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (book_id,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, "The book could not be deleted because of a database error."

        log_operation("BOOK_DELETE", None, f"book_id={book_id} history_removed={history}")
        return True, f"Book '{book_id}' deleted (removed {history} circulation record(s))."

    def get_book_status(self, book_id):
        """Return book details with current loans and the reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime",
                (book.book_id,),
            )
            queue = db_manager.execute_query(
                "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                "AND BookingState > 0 AND BorrowState = 0 ORDER BY BookingState",
                (book.book_id,),
            )
        except DatabaseError:
            return None
        return {"book": book, "loans": loans, "reservations": queue}


book_service = BookService()
