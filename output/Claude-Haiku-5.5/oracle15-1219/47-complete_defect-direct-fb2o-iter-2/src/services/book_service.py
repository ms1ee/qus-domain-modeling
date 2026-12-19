"""Book management: CRUD operations, multi-condition search and inventory fields."""
import sqlite3

from services.auth_service import auth_service
from services.errors import SYSTEM_ERROR, BusinessError
from utils.database import db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _actor():
    session = auth_service.current_user
    return session.get("StudentId") if session else "system"


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    FIELD_COLUMNS = {
        "book_name": "BookName",
        "auth": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
        "num_storage": "NumStorage",
    }
    OPTIONAL_FIELDS = ("category", "publisher", "publish_time")

    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        return rows[0] if rows else None

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Search books. Conditions are combined with AND; no condition returns all books.

        title: fuzzy (partial, case-insensitive for ASCII) match on the title.
        author, category, book_id, publisher: exact matches.
        """
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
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
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def get_all_books(self):
        return self.search_books()

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return rows[0]["c"] if rows else 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all seven attributes. Returns (success, message)."""
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        pub_time = _clean(publish_time)
        stock_text = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)

        valid, message = validator.validate_book_name(name)
        if not valid:
            return False, message
        valid, message = validator.validate_book_id(bid)
        if not valid:
            return False, message
        valid, message = validator.validate_author(author)
        if not valid:
            return False, message
        if cat:
            valid, message = validator.validate_category(cat)
            if not valid:
                return False, message
        if pub:
            valid, message = validator.validate_publisher(pub)
            if not valid:
                return False, message
        if pub_time:
            valid, message = validator.validate_date(pub_time)
            if not valid:
                return False, message
        valid, message = validator.validate_stock(stock_text)
        if not valid:
            return False, message
        stock = int(stock_text)

        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat or None, pub or None, pub_time or None, stock, stock),
            )
        except sqlite3.IntegrityError:
            return False, f"Book ID '{bid}' already exists."
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("add_book", _actor(), f"{bid} '{name}' stock={stock}")
        return True, f"Book '{name}' (ID {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, **changes):
        """Update book attributes. Keyword names: book_name, auth, category, publisher,
        publish_time, num_storage. Returns (success, message)."""
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        checkers = {
            "book_name": validator.validate_book_name,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_date,
            "num_storage": validator.validate_stock,
        }
        clean = {}
        for key, value in changes.items():
            if key not in checkers:
                return False, f"Unsupported field '{key}'."
            raw = _clean(value)
            if key in self.OPTIONAL_FIELDS and raw == "":
                clean[key] = None
                continue
            valid, message = checkers[key](raw)
            if not valid:
                return False, message
            clean[key] = int(raw) if key == "num_storage" else raw
        if not clean:
            return False, "No changes were provided."

        sets, params = [], []
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                )
                if not rows:
                    raise BusinessError("Book not found.")
                row = rows[0]
                if "num_storage" in clean:
                    new_total = clean["num_storage"]
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_total < on_loan:
                        raise BusinessError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                    if new_total < row["NumBookinged"]:
                        raise BusinessError(
                            f"Stock cannot be lower than the {row['NumBookinged']} pending reservations."
                        )
                    sets.append("NumStorage = ?")
                    params.append(new_total)
                    sets.append("NumCanBorrow = ?")
                    params.append(new_total - on_loan)
                for key, value in clean.items():
                    if key == "num_storage":
                        continue
                    sets.append(f"{self.FIELD_COLUMNS[key]} = ?")
                    params.append(value)
                sets.append("UpdateTime = CURRENT_TIMESTAMP")
                tx.update(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", params + [bid])
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("update_book", _actor(), f"{bid} fields={','.join(clean)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book with no active loans or reservations. Returns (success, message)."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                loans = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )[0]["c"]
                if loans:
                    raise BusinessError(f"Cannot delete: {loans} copy(ies) are currently on loan.")
                queued = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND ReturnTime IS NULL AND BookingState > 0",
                    (bid,),
                )[0]["c"]
                if queued:
                    raise BusinessError("Cannot delete: the book has pending reservations.")
                tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
                title = rows[0]["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("delete_book", _actor(), f"{bid} '{title}'")
        return True, f"Book '{title}' (ID {bid}) has been deleted."


book_service = BookService()
