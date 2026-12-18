"""Book catalogue service: CRUD, multi-condition search and inventory-aware updates."""

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def _strip(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _strip(value)
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 data items. Returns (success, message)."""
        name = _strip(book_name)
        bid = _strip(book_id)
        author = _strip(auth)
        category = _optional(category)
        publisher = _optional(publisher)
        publish_time = _optional(publish_time)
        stock_text = _strip(num_storage) if num_storage is not None else "0"
        checks = (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(stock_text),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(stock_text)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError:
            return False, "Could not add the book because of a database error."
        log_operation("add_book", _operator(), f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _strip(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. All supplied conditions must match.

        title: fuzzy (partial) match; author/category/book_id/publisher: exact match.
        """
        conditions, params = [], []
        if _strip(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_strip(title))}%")
        if _strip(author):
            conditions.append("Auth = ?")
            params.append(_strip(author))
        if _strip(category):
            conditions.append("Category = ?")
            params.append(_strip(category))
        if _strip(book_id):
            conditions.append("BookId = ?")
            params.append(_strip(book_id))
        if _strip(publisher):
            conditions.append("Publisher = ?")
            params.append(_strip(publisher))
        if not conditions:
            return self.get_all_books()
        sql = f"SELECT * FROM book WHERE {' AND '.join(conditions)} ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            log_error("search_books", "query failed")
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged; an empty string clears an optional field."""
        bid = _strip(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                book = rows[0]
                assignments, params = [], []

                if book_name is not None:
                    value = _strip(book_name)
                    ok, error = validator.validate_book_name(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    assignments.append("BookName = ?")
                    params.append(value)
                if auth is not None:
                    value = _strip(auth)
                    ok, error = validator.validate_author(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    assignments.append("Auth = ?")
                    params.append(value)
                if category is not None:
                    value = _optional(category)
                    ok, error = validator.validate_category(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    assignments.append("Category = ?")
                    params.append(value)
                if publisher is not None:
                    value = _optional(publisher)
                    ok, error = validator.validate_publisher(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    assignments.append("Publisher = ?")
                    params.append(value)
                if publish_time is not None:
                    value = _optional(publish_time)
                    ok, error = validator.validate_optional_date(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    assignments.append("PublishTime = ?")
                    params.append(value)
                if num_storage is not None:
                    text = _strip(num_storage)
                    ok, error = validator.validate_stock(text)
                    if not ok:
                        raise BusinessRuleError(error)
                    new_total = int(text)
                    loaned = int(book["NumStorage"]) - int(book["NumCanBorrow"])
                    new_available = new_total - loaned
                    if new_available < 0:
                        raise BusinessRuleError(
                            f"Cannot reduce stock to {new_total}: {loaned} copies are currently on loan."
                        )
                    if int(book["NumBookinged"]) > new_total:
                        raise BusinessRuleError(
                            f"Cannot reduce stock to {new_total}: {book['NumBookinged']} reservation(s) exist."
                        )
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_total, new_available]

                if not assignments:
                    raise BusinessRuleError("No changes were specified.")
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                db_manager.run(
                    conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_book", _operator(), f"book_id={bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only allowed when it has no circulation records."""
        bid = _strip(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                records = db_manager.fetch(
                    conn, "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?", (bid,)
                )[0]["n"]
                if records:
                    raise BusinessRuleError(
                        f"Book '{bid}' has {records} circulation record(s) and cannot be deleted."
                    )
                db_manager.run(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", _operator(), f"book_id={bid}")
        return True, f"Book '{bid}' has been deleted."

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookId",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_category_counts(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Total "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Total DESC"
            )
        except DatabaseError:
            return []


book_service = BookService()
