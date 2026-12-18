"""Book information management: CRUD, search and inventory fields."""
from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError, BusinessRuleError
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class BookService:

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        pub_time = _clean(publish_time) or None
        stock_raw = 0 if num_storage is None or _clean(num_storage) == "" else num_storage

        ok, msg = validator.validate_book_name(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_author(author)
        if not ok:
            return False, msg
        if cat:
            ok, msg = validator.validate_category(cat)
            if not ok:
                return False, msg
        if pub:
            ok, msg = validator.validate_publisher(pub)
            if not ok:
                return False, msg
        if pub_time:
            ok, msg = validator.validate_date(pub_time)
            if not ok:
                return False, msg
        ok, msg = validator.validate_non_negative_int(stock_raw, "Stock quantity")
        if not ok:
            return False, msg
        stock = int(_clean(stock_raw))

        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, datetime('now','localtime'), "
                "datetime('now','localtime'))",
                (name, bid, author, cat, pub, pub_time, stock, stock))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", _operator(), f"added book_id={bid} title={name}")
        return True, f"Book '{name}' (ID {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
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

    def count_books(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]
        except DatabaseError:
            return 0

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None = unchanged; empty string clears optional fields."""
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        updates = {}
        if book_name is not None:
            value = _clean(book_name)
            ok, msg = validator.validate_book_name(value)
            if not ok:
                return False, msg
            updates["BookName"] = value
        if auth is not None:
            value = _clean(auth)
            ok, msg = validator.validate_author(value)
            if not ok:
                return False, msg
            updates["Auth"] = value
        if category is not None:
            value = _clean(category)
            if value:
                ok, msg = validator.validate_category(value)
                if not ok:
                    return False, msg
            updates["Category"] = value or None
        if publisher is not None:
            value = _clean(publisher)
            if value:
                ok, msg = validator.validate_publisher(value)
                if not ok:
                    return False, msg
            updates["Publisher"] = value or None
        if publish_time is not None:
            value = _clean(publish_time)
            if value:
                ok, msg = validator.validate_date(value)
                if not ok:
                    return False, msg
            updates["PublishTime"] = value or None
        stock = None
        if num_storage is not None:
            ok, msg = validator.validate_non_negative_int(num_storage, "Stock quantity")
            if not ok:
                return False, msg
            stock = int(_clean(num_storage))

        def _work(conn):
            row = conn.execute(
                "SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()
            if row is None:
                raise BusinessRuleError("Book not found.")
            sets, params = [], []
            for column, value in updates.items():
                sets.append(f"{column} = ?")
                params.append(value)
            if stock is not None:
                old_storage = int(row["NumStorage"] or 0)
                old_available = int(row["NumCanBorrow"] or 0)
                new_available = max(0, min(old_available + (stock - old_storage), stock))
                sets.append("NumStorage = ?")
                params.append(stock)
                sets.append("NumCanBorrow = ?")
                params.append(new_available)
            if not sets:
                raise BusinessRuleError("No changes were provided.")
            sets.append("UpdateTime = datetime('now','localtime')")
            params.append(bid)
            conn.execute(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", tuple(params))
            return True

        try:
            db_manager.run_in_transaction(_work)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", _operator(), f"updated book_id={bid}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book. The caller must obtain confirmation first."""
        bid = _clean(book_id)

        def _work(conn):
            row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            if row is None:
                raise BusinessRuleError("Book not found.")
            active = conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                (bid,)).fetchone()["c"]
            if active:
                raise BusinessRuleError(
                    f"Cannot delete: {active} copy/copies are currently on loan.")
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
            return row["BookName"]

        try:
            title = db_manager.run_in_transaction(_work)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", _operator(), f"deleted book_id={bid}")
        return True, f"Book '{title}' (ID {bid}) has been deleted."

    # ----- search ----------------------------------------------------------
    @staticmethod
    def _escape_like(keyword):
        return keyword.replace("!", "!!").replace("%", "!%").replace("_", "!_")

    def search_books(self, book_name=None, auth=None, category=None, publisher=None,
                     book_id=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches."""
        clauses, params = [], []
        if book_name is not None:
            keyword = _clean(book_name)
            if not keyword or len(keyword) > 30:
                return []
            clauses.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{self._escape_like(keyword)}%")
        if auth is not None:
            clauses.append("Auth = ?")
            params.append(_clean(auth))
        if category is not None:
            clauses.append("Category = ?")
            params.append(_clean(category))
        if publisher is not None:
            clauses.append("Publisher = ?")
            params.append(_clean(publisher))
        if book_id is not None:
            clauses.append("BookId = ?")
            params.append(_clean(book_id))
        if not clauses:
            return self.get_all_books()
        sql = f"SELECT * FROM book WHERE {' AND '.join(clauses)} ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []

    def search_by_title(self, keyword):
        return self.search_books(book_name=keyword)

    def search_by_author(self, author):
        return self.search_books(auth=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def search_by_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []


book_service = BookService()
