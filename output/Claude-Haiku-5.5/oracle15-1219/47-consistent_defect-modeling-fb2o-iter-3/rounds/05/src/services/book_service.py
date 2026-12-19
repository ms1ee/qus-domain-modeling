"""Book catalogue management: CRUD operations and multi-condition search."""
from models.entities import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_all
from utils.logger import log_operation
from utils.validators import is_blank, validator


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _clean(value):
    """Strip a value; blank values become None."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class BookService:
    """Book information management."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (bool success, str message)."""
        name = _clean(book_name) or ""
        bid = _clean(book_id) or ""
        author = _clean(auth) or ""
        cat = _clean(category)
        pub = _clean(publisher)
        pub_date = _clean(publish_time)
        stock_text = _clean(num_storage) or "0"

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_stock(stock_text),
        ]
        if cat is not None:
            checks.append(validator.validate_category(cat))
        if pub is not None:
            checks.append(validator.validate_publisher(pub))
        if pub_date is not None:
            checks.append(validator.validate_date(pub_date))
        for ok, err in checks:
            if not ok:
                return False, err
        stock = int(stock_text)

        try:
            with db_manager.transaction() as conn:
                if fetch_all(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID '{bid}' already exists. Each book ID must be unique."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (name, bid, author, cat, pub, pub_date, stock, stock),
                )
        except DatabaseError:
            return False, "Could not add the book because of a database error."

        log_operation("add_book", auth_service.operator_id(),
                      f"added book id={bid} title='{name}' stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) was added successfully with stock {stock}."

    def get_book_by_id(self, book_id):
        """Exact lookup by book ID. Returns Book or None."""
        bid = _clean(book_id)
        if bid is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list:
        """All books ordered by title."""
        return self.search_books()

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None) -> list:
        """Multi-condition search. All supplied conditions are combined with AND.

        - title: fuzzy (partial) match
        - author, category, publisher, book_id: exact match
        """
        conditions = []
        params = []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_clean(title))}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def search_by_title(self, keyword) -> list:
        return self.search_books(title=keyword)

    def search_by_author(self, author) -> list:
        return self.search_books(author=author)

    def search_by_category(self, category) -> list:
        return self.search_books(category=category)

    def search_by_publisher(self, publisher) -> list:
        return self.search_books(publisher=publisher)

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book information. None keeps a field; '' clears an optional field.

        Returns (bool success, str message).
        """
        bid = _clean(book_id) or ""
        assignments = []
        params = []

        if book_name is not None:
            ok, err = validator.validate_book_name(book_name)
            if not ok:
                return False, err
            assignments.append("BookName = ?")
            params.append(str(book_name).strip())
        if auth is not None:
            ok, err = validator.validate_author(auth)
            if not ok:
                return False, err
            assignments.append("Auth = ?")
            params.append(str(auth).strip())
        if category is not None:
            if is_blank(category):
                assignments.append("Category = NULL")
            else:
                ok, err = validator.validate_category(category)
                if not ok:
                    return False, err
                assignments.append("Category = ?")
                params.append(str(category).strip())
        if publisher is not None:
            if is_blank(publisher):
                assignments.append("Publisher = NULL")
            else:
                ok, err = validator.validate_publisher(publisher)
                if not ok:
                    return False, err
                assignments.append("Publisher = ?")
                params.append(str(publisher).strip())
        if publish_time is not None:
            if is_blank(publish_time):
                assignments.append("PublishTime = NULL")
            else:
                ok, err = validator.validate_date(publish_time)
                if not ok:
                    return False, err
                assignments.append("PublishTime = ?")
                params.append(str(publish_time).strip())
        if num_storage is not None:
            ok, err = validator.validate_stock(num_storage)
            if not ok:
                return False, err
            stock = int(str(num_storage).strip())
            assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
            params += [stock, stock]

        if not assignments:
            return False, "No changes were entered."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")

        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, "Book not found."
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    tuple(params) + (bid,),
                )
        except DatabaseError:
            return False, "Update failed because of a database error."

        log_operation("update_book", auth_service.operator_id(), f"updated book id={bid}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, message)."""
        bid = _clean(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, "Book not found."
                records = fetch_all(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,)
                )[0]["cnt"]
                if int(records) > 0:
                    return False, ("This book has circulation records (loans or reservations) "
                                   "and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."

        log_operation("delete_book", auth_service.operator_id(), f"deleted book id={bid}")
        return True, f"Book {bid} has been deleted."


book_service = BookService()
