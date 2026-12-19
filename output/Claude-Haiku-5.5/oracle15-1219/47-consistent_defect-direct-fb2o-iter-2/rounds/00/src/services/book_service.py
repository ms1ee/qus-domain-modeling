"""Book catalogue management: CRUD operations, multi-condition search and inventory fields."""

from models.entities import Book
from utils.database import DatabaseError, db_manager
from utils.logger import get_actor, log_operation
from utils.validators import validator

UPDATABLE_FIELDS = {"book_name", "auth", "category", "publisher", "publish_time", "num_storage"}
BOOK_COLUMN_MAP = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
}


class BookService:
    @staticmethod
    def _present(value):
        return value is not None and str(value).strip() != ""

    def _validate_book(self, book_name, book_id, auth, category, publisher, publish_time):
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
        ]
        if self._present(category):
            checks.append(validator.validate_category(category))
        if self._present(publisher):
            checks.append(validator.validate_publisher(publisher))
        if self._present(publish_time):
            checks.append(validator.validate_date(publish_time))
        for ok, message in checks:
            if not ok:
                return False, message
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        ok, message = self._validate_book(book_name, book_id, auth, category, publisher, publish_time)
        if not ok:
            return False, message
        stock_text = str(num_storage).strip() if self._present(num_storage) else "0"
        ok, message = validator.validate_stock(stock_text)
        if not ok:
            return False, message
        stock = int(stock_text)
        bid = str(book_id).strip()
        name = str(book_name).strip()
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    name,
                    bid,
                    str(auth).strip(),
                    str(category).strip() if self._present(category) else None,
                    str(publisher).strip() if self._present(publisher) else None,
                    str(publish_time).strip() if self._present(publish_time) else None,
                    stock,
                    stock,
                ),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("add_book", get_actor(), f"book_id={bid}, title={name}, stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; the other conditions are exact. Conditions are ANDed."""
        conditions, params = [], []
        if self._present(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{str(title).strip()}%")
        if self._present(author):
            conditions.append("Auth = ?")
            params.append(str(author).strip())
        if self._present(category):
            conditions.append("Category = ?")
            params.append(str(category).strip())
        if self._present(book_id):
            conditions.append("BookId = ?")
            params.append(str(book_id).strip())
        if self._present(publisher):
            conditions.append("Publisher = ?")
            params.append(str(publisher).strip())
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def has_circulation_records(self, book_id):
        try:
            rows = db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?", (str(book_id).strip(),)
            )
        except DatabaseError:
            return True  # fail safe
        return bool(rows and rows[0]["n"])

    def update_book(self, book_id, **changes):
        """Update allowed fields. Stock changes keep the available count consistent with loans."""
        bid = str(book_id or "").strip()
        if not changes:
            return False, "No changes were provided."
        unknown = set(changes) - UPDATABLE_FIELDS
        if unknown:
            return False, f"Unsupported field(s): {', '.join(sorted(unknown))}."

        cleaned = {}
        for field, value in changes.items():
            text = "" if value is None else str(value).strip()
            if field == "book_name":
                ok, message = validator.validate_book_title(text)
                cleaned[field] = text
            elif field == "auth":
                ok, message = validator.validate_author(text)
                cleaned[field] = text
            elif field == "category":
                ok, message = (True, "") if not text else validator.validate_category(text)
                cleaned[field] = text or None
            elif field == "publisher":
                ok, message = (True, "") if not text else validator.validate_publisher(text)
                cleaned[field] = text or None
            elif field == "publish_time":
                ok, message = (True, "") if not text else validator.validate_date(text)
                cleaned[field] = text or None
            else:  # num_storage
                ok, message = validator.validate_stock(text)
                cleaned[field] = int(text) if ok else None
            if not ok:
                return False, message

        try:
            with db_manager.transaction() as tx:
                row = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    return False, f"Book '{bid}' not found."
                assignments, params = [], []
                for field, value in cleaned.items():
                    if field == "num_storage":
                        borrowed = row["NumStorage"] - row["NumCanBorrow"]
                        if value < borrowed:
                            return False, f"Stock cannot be less than {borrowed}, the number of copies currently on loan."
                        if value < row["NumBookinged"]:
                            return False, f"Stock cannot be less than {row['NumBookinged']}, the number of current reservations."
                        assignments.append("NumStorage = ?")
                        params.append(value)
                        assignments.append("NumCanBorrow = ?")
                        params.append(value - borrowed)
                    else:
                        assignments.append(f"{BOOK_COLUMN_MAP[field]} = ?")
                        params.append(value)
                if not assignments:
                    return False, "No changes were provided."
                tx.update(
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    params + [bid],
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_book", get_actor(), f"book_id={bid}, fields={','.join(cleaned)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        bid = str(book_id or "").strip()
        try:
            with db_manager.transaction() as tx:
                if tx.one("SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                    return False, f"Book '{bid}' not found."
                count = tx.one("SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?", (bid,))["n"]
                if count:
                    return False, "This book has circulation records and cannot be deleted."
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("delete_book", get_actor(), f"book_id={bid}")
        return True, f"Book '{bid}' deleted."


book_service = BookService()
