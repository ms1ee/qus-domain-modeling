"""Book management: CRUD, multi-condition search and inventory fields."""
from config.settings import LOW_STOCK_THRESHOLD
from services.common import clean, current_operator, db_guard
from utils.database import db_manager
from utils.logger import log_operation
from utils.validators import validator


class BookService:
    """Manages the book table. NumStorage/NumCanBorrow follow stock, NumBookinged follows the queue."""

    SEARCH_MODES = {
        "title": ("BookName LIKE ? ESCAPE '\\'", "fuzzy"),
        "author": ("Auth = ?", "exact"),
        "category": ("Category = ?", "exact"),
        "book_id": ("BookId = ?", "exact"),
        "publisher": ("Publisher = ?", "exact"),
    }

    UPDATABLE_FIELDS = {
        "book_name": "BookName",
        "auth": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
        "num_storage": "NumStorage",
    }

    @db_guard
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = clean(book_name)
        bid = clean(book_id)
        author = clean(auth)
        cat = clean(category) or None
        pub = clean(publisher) or None
        pt = clean(publish_time) or None
        for ok, msg in (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pt or ""),
        ):
            if not ok:
                return False, msg
        ok, msg = validator.validate_stock(0 if num_storage is None else num_storage)
        if not ok:
            return False, msg
        stock = validator.parse_int(0 if num_storage is None else num_storage)
        if self.get_book_by_id(bid) is not None:
            return False, f"A book with ID '{bid}' already exists."
        db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat, pub, pt, stock, stock),
        )
        log_operation("BOOK_ADD", current_operator(), f"added book {bid} '{name}' with {stock} copies")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def count_books(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]

    def search_books(self, mode, keyword):
        """mode: title (fuzzy), author, category, book_id, publisher (exact)."""
        if mode not in self.SEARCH_MODES:
            return []
        text = clean(keyword)
        if mode == "title":
            escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            where, value = self.SEARCH_MODES[mode][0], f"%{escaped}%"
        else:
            where, value = self.SEARCH_MODES[mode][0], text
        return db_manager.execute_query(f"SELECT * FROM book WHERE {where} ORDER BY BookName", (value,))

    def get_low_stock_books(self, threshold=None):
        limit = LOW_STOCK_THRESHOLD if threshold is None else threshold
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (limit,),
        )

    @db_guard
    def update_book(self, book_id, **fields):
        bid = clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        if not fields:
            return False, "No changes were provided."
        assignments, params, changed = [], [], []
        for key, value in fields.items():
            if key not in self.UPDATABLE_FIELDS:
                return False, f"Unknown field '{key}'."
            column = self.UPDATABLE_FIELDS[key]
            if key == "book_name":
                ok, msg = validator.validate_book_title(value)
                value = clean(value)
            elif key == "auth":
                ok, msg = validator.validate_author(value)
                value = clean(value)
            elif key == "category":
                ok, msg = validator.validate_category(value)
                value = clean(value) or None
            elif key == "publisher":
                ok, msg = validator.validate_publisher(value)
                value = clean(value) or None
            elif key == "publish_time":
                ok, msg = validator.validate_optional_date(value)
                value = clean(value) or None
            else:
                ok, msg = validator.validate_stock(value)
                value = validator.parse_int(value)
            if not ok:
                return False, msg
            assignments.append(f"{column} = ?")
            params.append(value)
            changed.append(column)
            if key == "num_storage":
                assignments.append("NumCanBorrow = ?")
                params.append(value)
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(bid)
        db_manager.execute_update(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params))
        log_operation("BOOK_UPDATE", current_operator(), f"updated book {bid}: {', '.join(changed)}")
        return True, f"Book {bid} updated successfully."

    @db_guard
    def delete_book(self, book_id):
        bid = clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        records = db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))
        if records[0]["c"] > 0:
            return False, "This book has circulation records and cannot be deleted."
        db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("BOOK_DELETE", current_operator(), f"deleted book {bid}")
        return True, f"Book {bid} deleted successfully."


book_service = BookService()
