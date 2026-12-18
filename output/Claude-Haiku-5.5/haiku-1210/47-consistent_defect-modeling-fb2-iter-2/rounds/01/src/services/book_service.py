"""Book catalogue management: CRUD and search."""
from models.entities import Book
from services.common import clean, current_actor_id
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


class BookService:
    """Provides book operations. Permission checks happen in the menus."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = clean(book_name)
        bid = clean(book_id)
        author = clean(auth)
        cat = clean(category)
        pub = clean(publisher)
        pt = clean(publish_time)
        stock_text = clean(num_storage) or "0"
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_non_negative_int(stock_text),
        ]
        if pt:
            checks.append(validator.validate_date(pt))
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
                (name, bid, author, cat or None, pub or None, pt or None, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("add_book", current_actor_id(), f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return self._query_books("SELECT * FROM book ORDER BY BookName, BookId")

    def search_by_title(self, keyword):
        kw = clean(keyword)
        if not kw:
            return []
        return self._query_books("SELECT * FROM book WHERE BookName LIKE ? ORDER BY BookName", (f"%{kw}%",))

    def search_by_author(self, author):
        return self._query_books("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (clean(author),))

    def search_by_category(self, category):
        return self._query_books("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (clean(category),))

    def search_by_publisher(self, publisher):
        return self._query_books("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (clean(publisher),))

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book is not None else []

    def _query_books(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM book")
            return int(rows[0]["total"])
        except DatabaseError:
            return 0

    def update_book(self, book_id, **changes):
        """Update book fields. Stock changes keep the on-loan count consistent."""
        bid = clean(book_id)
        unknown = set(changes) - set(FIELD_COLUMNS)
        if unknown:
            return False, f"Unknown field(s): {', '.join(sorted(unknown))}."
        normalized = {}
        for key, raw in changes.items():
            text = clean(raw)
            if key == "book_name":
                ok, error = validator.validate_book_name(text)
            elif key == "auth":
                ok, error = validator.validate_author(text)
            elif key == "category":
                ok, error = validator.validate_category(text)
            elif key == "publisher":
                ok, error = validator.validate_publisher(text)
            elif key == "publish_time":
                ok, error = (validator.validate_date(text) if text else (True, ""))
            else:  # num_storage
                ok, error = validator.validate_non_negative_int(text)
            if not ok:
                return False, error
            if key == "num_storage":
                normalized[key] = int(text)
            else:
                normalized[key] = text or None
        if not normalized:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                result = self._update_in_tx(conn, bid, normalized)
        except DatabaseError as exc:
            return False, str(exc)
        return result

    def _update_in_tx(self, conn, bid, normalized):
        row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
        if row is None:
            return False, "Book not found."
        row = dict(row)
        assignments, params = [], []
        for key, value in normalized.items():
            if key == "num_storage":
                continue
            assignments.append(f"{FIELD_COLUMNS[key]} = ?")
            params.append(value)
        if "num_storage" in normalized:
            new_storage = normalized["num_storage"]
            on_loan = int(row["NumStorage"]) - int(row["NumCanBorrow"])
            if new_storage < on_loan:
                return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
            if new_storage < int(row["NumBookinged"]):
                return False, f"Stock cannot be lower than the {row['NumBookinged']} pending reservation(s)."
            assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
            params += [new_storage, new_storage - on_loan]
        params.append(bid)
        conn.execute(
            f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            tuple(params),
        )
        log_operation("update_book", current_actor_id(), f"book_id={bid} changes={sorted(normalized)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        bid = clean(book_id)
        try:
            with db_manager.transaction() as conn:
                result = self._delete_in_tx(conn, bid)
        except DatabaseError as exc:
            return False, str(exc)
        return result

    def _delete_in_tx(self, conn, bid):
        row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
        if row is None:
            return False, "Book not found."
        count = conn.execute("SELECT COUNT(*) FROM user_book WHERE BookId = ?", (bid,)).fetchone()[0]
        if count:
            return False, (
                f"Cannot delete '{row['BookName']}': {count} circulation record(s) exist. "
                "Only books without circulation records can be deleted."
            )
        conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("delete_book", current_actor_id(), f"book_id={bid}")
        return True, f"Book '{row['BookName']}' (ID: {bid}) deleted."


book_service = BookService()
