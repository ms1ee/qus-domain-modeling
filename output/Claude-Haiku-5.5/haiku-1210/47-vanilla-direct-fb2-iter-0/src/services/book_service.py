"""Book information management: CRUD operations and multi-condition search."""
from utils.database import DatabaseError, db_manager, tx_query, tx_update
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _clean(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


class BookService:
    def get_book_by_id(self, book_id):
        """Return the book record as a dict, or None. Raises DatabaseError on failure."""
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (_clean(book_id),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")

    def count_books(self):
        return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")[0]["cnt"]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 information items. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        pdate = _clean(publish_time) or None
        for ok, error in (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat or ""),
            validator.validate_publisher(pub or ""),
            validator.validate_stock(str(num_storage if num_storage is not None else 0)),
        ):
            if not ok:
                return False, error
        if pdate is not None:
            ok, error = validator.validate_date(pdate)
            if not ok:
                return False, error
        stock = int(str(num_storage if num_storage is not None else 0))
        try:
            with db_manager.transaction() as conn:
                if tx_query(conn, "SELECT 1 AS x FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID '{bid}' already exists. Please use a unique ID."
                tx_update(conn,
                          "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                          "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                          (name, bid, author, cat, pub, pdate, stock, stock))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("add book", "admin", f"book '{bid}' added with {stock} copies")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps the current value; empty text clears optional fields."""
        bid = _clean(book_id)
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
            if _clean(publish_time) == "":
                updates["PublishTime"] = None
            else:
                ok, error = validator.validate_date(publish_time)
                if not ok:
                    return False, error
                updates["PublishTime"] = _clean(publish_time)
        new_stock = None
        if num_storage is not None:
            ok, error = validator.validate_stock(str(num_storage))
            if not ok:
                return False, error
            new_stock = int(str(num_storage))
        if not updates and new_stock is None:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                rows = tx_query(conn, "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                                (bid,))
                if not rows:
                    return False, f"No book found with ID '{bid}'."
                current = rows[0]
                if new_stock is not None:
                    loaned = int(current["NumStorage"]) - int(current["NumCanBorrow"])
                    if new_stock < loaned:
                        return False, f"Stock cannot be lower than the {loaned} copy(ies) currently on loan."
                    if new_stock < int(current["NumBookinged"]):
                        return False, (f"Stock cannot be lower than the {current['NumBookinged']} "
                                       f"pending reservation(s).")
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = new_stock - loaned
                assignments = ", ".join(f"{column} = ?" for column in updates)
                params = tuple(list(updates.values()) + [bid])
                tx_update(conn, f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP "
                                f"WHERE BookId = ?", params)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update book", "admin", f"book '{bid}' updated: {', '.join(updates)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books without circulation records can be deleted."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if not tx_query(conn, "SELECT 1 AS x FROM book WHERE BookId = ?", (bid,)):
                    return False, f"No book found with ID '{bid}'."
                records = tx_query(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?",
                                   (bid,))[0]["cnt"]
                if records > 0:
                    return False, (f"Book '{bid}' has {records} circulation record(s) and cannot be deleted.")
                tx_update(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("delete book", "admin", f"book '{bid}' deleted")
        return True, f"Book '{bid}' has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches.
        Conditions are combined with AND; no conditions returns all books."""
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{_escape_like(_clean(title))}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, tuple(params))


book_service = BookService()
