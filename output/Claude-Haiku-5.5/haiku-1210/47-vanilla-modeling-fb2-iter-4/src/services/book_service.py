"""Book catalogue service: CRUD and multi-condition search."""
from models.entities import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."

SEARCH_FIELDS = {
    "title": ("BookName", True),       # fuzzy (partial) match
    "author": ("Auth", False),         # exact match
    "category": ("Category", False),   # exact (filter) match
    "book_id": ("BookId", False),      # exact match
    "publisher": ("Publisher", False), # exact match
}

UPDATABLE_FIELDS = {
    "book_name": ("BookName", lambda v: validator.validate_book_name(v)),
    "auth": ("Auth", lambda v: validator.validate_author(v)),
    "category": ("Category", lambda v: validator.validate_category(v)),
    "publisher": ("Publisher", lambda v: validator.validate_publisher(v)),
    "publish_time": ("PublishTime", lambda v: validator.validate_publish_time(v)),
    "num_storage": ("NumStorage", lambda v: validator.validate_stock(v)),
}


def _s(value):
    return "" if value is None else str(value).strip()


def _none_if_blank(value):
    text = _s(value)
    return text or None


class BookService:
    """Book operations. Permission checks are performed by the menus."""

    @staticmethod
    def _check_fields(book_name, book_id, auth, category, publisher, publish_time):
        checks = (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_publish_time(publish_time),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        book_name, book_id, auth = _s(book_name), _s(book_id), _s(auth)
        category, publisher, publish_time = _none_if_blank(category), _none_if_blank(publisher), _none_if_blank(publish_time)
        ok, msg = self._check_fields(book_name, book_id, auth, category, publisher, publish_time)
        if not ok:
            return False, msg
        if num_storage is None:
            num_storage = 0
        ok, msg = validator.validate_stock(num_storage)
        if not ok:
            return False, msg
        stock = int(num_storage)
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID '{book_id}' already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("ADD_BOOK", auth_service.actor_id(), f"Added book {book_id}: {book_name}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the Book with the given ID, or None."""
        if not book_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_s(book_id),))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def count_books(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"])
        except DatabaseError:
            return 0

    def update_book(self, book_id, **fields):
        """Update book fields. Stock changes keep the available quantity consistent.

        Returns (success, message).
        """
        if not fields:
            return False, "No changes were specified."
        for key, value in fields.items():
            if key not in UPDATABLE_FIELDS:
                return False, f"Unknown field '{key}'."
            column, check = UPDATABLE_FIELDS[key]
            ok, msg = check(value if key == "num_storage" else _s(value))
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    return False, "Book not found."
                current = Book.from_row(rows[0])
                assignments, params = [], []
                for key, value in fields.items():
                    if key == "num_storage":
                        new_total = int(value)
                        on_loan = current.num_storage - current.num_can_borrow
                        if new_total < on_loan:
                            return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                        if new_total < current.num_booking:
                            return False, f"Stock cannot be lower than the {current.num_booking} pending reservations."
                        assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                        params += [new_total, new_total - on_loan]
                    else:
                        column = UPDATABLE_FIELDS[key][0]
                        assignments.append(f"{column} = ?")
                        params.append(_none_if_blank(value) if key in ("category", "publisher", "publish_time") else _s(value))
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                tx.update(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params + [book_id]))
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("UPDATE_BOOK", auth_service.actor_id(), f"Updated book {book_id}: {sorted(fields)}")
        return True, f"Book '{book_id}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT 1 AS x FROM book WHERE BookId = ?", (book_id,)):
                    return False, "Book not found."
                count = tx.query("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book_id,))[0]["c"]
                if count:
                    return False, "Cannot delete: this book has circulation records (loans or reservations)."
                tx.update("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("DELETE_BOOK", auth_service.actor_id(), f"Deleted book {book_id}")
        return True, f"Book '{book_id}' has been deleted."

    def search_books(self, criterion, keyword):
        """Search books. criterion: title | author | category | book_id | publisher."""
        if criterion not in SEARCH_FIELDS:
            return []
        keyword = _s(keyword)
        column, fuzzy = SEARCH_FIELDS[criterion]
        try:
            if fuzzy:
                escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                sql = f"SELECT * FROM book WHERE {column} LIKE ? ESCAPE '\\' ORDER BY BookId"
                rows = db_manager.execute_query(sql, (f"%{escaped}%",))
            else:
                sql = f"SELECT * FROM book WHERE {column} = ? ORDER BY BookId"
                rows = db_manager.execute_query(sql, (keyword,))
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]


book_service = BookService()
