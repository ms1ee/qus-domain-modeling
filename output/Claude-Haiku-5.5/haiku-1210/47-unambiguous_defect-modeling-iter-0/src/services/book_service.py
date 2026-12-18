"""Book catalogue management with inventory bookkeeping."""
from utils.database import BusinessRuleError, DatabaseError, db_manager, fetch_dicts
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class BookService:
    @staticmethod
    def _check_required(book_name, book_id, auth, category, publisher, publish_time):
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ]
        if publish_time not in (None, ""):
            checks.append(validator.validate_date(publish_time))
        for ok, error in checks:
            if not ok:
                return error
        return None

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        category_value = _clean(category) or None
        publisher_value = _clean(publisher) or None
        time_value = _clean(publish_time) or None
        stock_text = _clean(num_storage) or "0"

        error = self._check_required(name, bid, author, category_value,
                                     publisher_value, time_value)
        if error:
            return False, error
        ok, error = validator.validate_stock(stock_text)
        if not ok:
            return False, error
        stock = int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if fetch_dicts(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessRuleError(
                        f"Book ID {bid} already exists. Use the update function to change its information."
                    )
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, category_value, publisher_value, time_value, stock, stock),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("add_book", str(exc))
            return False, "Database error: the book could not be saved."
        log_operation("BOOK_ADD", "system", f"added book {bid} '{name}' with {stock} copies")
        return True, f"Book '{name}' (ID: {bid}) was added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        except DatabaseError as exc:
            log_error("get_book_by_id", str(exc))
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError as exc:
            log_error("get_all_books", str(exc))
            return []

    def count_books(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
            return int(rows[0]["cnt"]) if rows else 0
        except DatabaseError:
            return 0

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        """Update the fields that are not None. Empty optional text clears the field."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = fetch_dicts(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError("Book not found.")
                current = rows[0]
                changes = {}
                if book_name is not None:
                    value = _clean(book_name)
                    ok, error = validator.validate_book_name(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    changes["BookName"] = value
                if auth is not None:
                    value = _clean(auth)
                    ok, error = validator.validate_author(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    changes["Auth"] = value
                if category is not None:
                    value = _clean(category)
                    ok, error = validator.validate_category(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    changes["Category"] = value or None
                if publisher is not None:
                    value = _clean(publisher)
                    ok, error = validator.validate_publisher(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    changes["Publisher"] = value or None
                if publish_time is not None:
                    value = _clean(publish_time)
                    if value:
                        ok, error = validator.validate_date(value)
                        if not ok:
                            raise BusinessRuleError(error)
                    changes["PublishTime"] = value or None
                if num_storage is not None:
                    value = _clean(num_storage)
                    ok, error = validator.validate_stock(value)
                    if not ok:
                        raise BusinessRuleError(error)
                    new_total = int(value)
                    total = int(current["NumStorage"] or 0)
                    available = int(current["NumCanBorrow"] or 0)
                    on_loan = total - available
                    queued = int(current["NumBookinged"] or 0)
                    if new_total < on_loan:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {on_loan} copies currently on loan."
                        )
                    if new_total < queued:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {queued} reservations in the queue."
                        )
                    changes["NumStorage"] = new_total
                    changes["NumCanBorrow"] = new_total - on_loan
                if not changes:
                    raise BusinessRuleError("No changes were provided.")
                set_sql = ", ".join(f"{column} = ?" for column in changes)
                conn.execute(f"UPDATE book SET {set_sql} WHERE BookId = ?",
                             list(changes.values()) + [bid])
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("update_book", str(exc))
            return False, "Database error: the book could not be updated."
        log_operation("BOOK_UPDATE", "system", f"book {bid} updated: {', '.join(changes)}")
        return True, f"Book {bid} was updated successfully. Changes confirmed in the database."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = fetch_dicts(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError("Book not found.")
                book = rows[0]
                on_loan = int(book["NumStorage"] or 0) - int(book["NumCanBorrow"] or 0)
                if on_loan > 0:
                    raise BusinessRuleError(
                        f"Cannot delete: {on_loan} cop(y/ies) are currently on loan."
                    )
                if int(book["NumBookinged"] or 0) > 0:
                    raise BusinessRuleError("Cannot delete: there are reservations in the queue.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("delete_book", str(exc))
            return False, "Database error: the book could not be deleted."
        log_operation("BOOK_DELETE", "system", f"book {bid} deleted")
        return True, f"Book {bid} was deleted."


book_service = BookService()
