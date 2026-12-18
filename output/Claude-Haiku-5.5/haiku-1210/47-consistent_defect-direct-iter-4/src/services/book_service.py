"""Book catalogue services: CRUD, multi-condition search and inventory queries."""
from datetime import date

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _text(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _text(value)
    return text if text else None


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _operator():
    return auth_service.current_operator()


class BookService:
    """Book records and inventory maintenance.

    Inventory semantics:
      NumStorage   - total copies owned
      NumCanBorrow - copies currently on the shelf (available)
      NumBookinged - number of users waiting in the reservation queue
    """

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (_text(book_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def get_inventory(self, book_id):
        """Return stock, available, on-loan and reserved counts for a book, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        return {
            "storage": book["NumStorage"],
            "available": book["NumCanBorrow"],
            "on_loan": book["NumStorage"] - book["NumCanBorrow"],
            "reserved": book["NumBookinged"],
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (threshold,))
        except DatabaseError:
            return []

    def _normalise_book(self, book_name, book_id, auth, category, publisher, publish_time, num_storage):
        """Validate all book fields. Returns (dict or None, error message)."""
        if isinstance(publish_time, date):
            publish_text = publish_time.isoformat()
        else:
            publish_text = _text(publish_time)
        stock_text = "0" if num_storage is None else _text(num_storage)
        checks = (
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_text),
            validator.validate_stock(stock_text),
        )
        for ok, msg in checks:
            if not ok:
                return None, msg
        return {
            "book_name": _text(book_name),
            "book_id": _text(book_id),
            "auth": _text(auth),
            "category": _optional(category),
            "publisher": _optional(publisher),
            "publish_time": _optional(publish_text),
            "stock": int(stock_text),
        }, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        data, error = self._normalise_book(book_name, book_id, auth, category,
                                           publisher, publish_time, num_storage)
        if error:
            return False, error
        bid = data["book_id"]
        try:
            with db_manager.transaction() as tx:
                if tx.query("SELECT 1 AS x FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessRuleError(
                        f"Book ID '{bid}' already exists. Use the update function to change its details.")
                tx.update(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (data["book_name"], bid, data["auth"], data["category"], data["publisher"],
                     data["publish_time"], data["stock"], data["stock"]),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", _operator(),
                      f"added book {bid} '{data['book_name']}' with {data['stock']} copies")
        return True, f"Book '{data['book_name']}' (ID: {bid}) added successfully with {data['stock']} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        """Update book fields; None leaves a field unchanged. Returns (success, message)."""
        bid = _text(book_id)
        assignments, params, changed = [], [], []

        def add(column, value):
            assignments.append(f"{column} = ?")
            params.append(value)
            changed.append(column)

        try:
            if book_name is not None:
                ok, msg = validator.validate_book_title(book_name)
                if not ok:
                    return False, msg
                add("BookName", _text(book_name))
            if auth is not None:
                ok, msg = validator.validate_author(auth)
                if not ok:
                    return False, msg
                add("Auth", _text(auth))
            if category is not None:
                ok, msg = validator.validate_category(category)
                if not ok:
                    return False, msg
                add("Category", _optional(category))
            if publisher is not None:
                ok, msg = validator.validate_publisher(publisher)
                if not ok:
                    return False, msg
                add("Publisher", _optional(publisher))
            if publish_time is not None:
                if isinstance(publish_time, date):
                    publish_time = publish_time.isoformat()
                ok, msg = validator.validate_optional_date(publish_time)
                if not ok:
                    return False, msg
                add("PublishTime", _optional(publish_time))
            new_stock = None
            if num_storage is not None:
                ok, msg = validator.validate_stock(num_storage)
                if not ok:
                    return False, msg
                new_stock = int(_text(num_storage))
            if not assignments and new_stock is None:
                return False, "No changes were provided."

            with db_manager.transaction() as tx:
                rows = tx.query("SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError("Book not found.")
                current = rows[0]
                if new_stock is not None:
                    on_loan = current["NumStorage"] - current["NumCanBorrow"]
                    if new_stock < on_loan:
                        raise BusinessRuleError(
                            f"Stock cannot be less than the {on_loan} copies currently on loan.")
                    if new_stock < current["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be less than the {current['NumBookinged']} queued reservations.")
                    add("NumStorage", new_stock)
                    add("NumCanBorrow", new_stock - on_loan)
                tx.update(
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    tuple(params) + (bid,),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", _operator(), f"updated book {bid}: {', '.join(changed)}")
        return True, f"Book {bid} updated successfully. Changed: {', '.join(changed)}."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = _text(book_id)
        try:
            with db_manager.transaction() as tx:
                books = tx.query("SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessRuleError("Book not found.")
                records = tx.query("SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,))[0]["cnt"]
                if records > 0:
                    raise BusinessRuleError("This book has circulation records and cannot be deleted.")
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", _operator(), f"deleted book {bid}")
        return True, f"Book {bid} deleted successfully."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions, params = [], []
        keyword = _text(title)
        if keyword:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(keyword)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            if _text(value):
                conditions.append(f"{column} = ?")
                params.append(_text(value))
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []


book_service = BookService()
