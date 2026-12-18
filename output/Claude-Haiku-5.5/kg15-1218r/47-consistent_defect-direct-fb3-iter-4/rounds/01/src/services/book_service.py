"""Book catalogue services: CRUD, multi-condition search and inventory fields."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)


def _clean(value):
    return "" if value is None else str(value).strip()


def _actor():
    return auth_service.current_student_id() or "guest"


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def get_book_by_id(self, book_id):
        book_id = _clean(book_id)
        if not book_id:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def count_books(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"])
        except DatabaseError:
            return 0

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions, params = [], []
        title = _clean(title)
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            value = _clean(value)
            if value:
                conditions.append(f"{column} = ?")
                params.append(value)
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        for ok, error in (
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(num_storage),
        ):
            if not ok:
                return False, error
        stock = validator.parse_int(num_storage)
        if stock is None:
            stock = 0
        if self.get_book_by_id(book_id) is not None:
            return False, "A book with this ID already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category or None, publisher or None,
                 publish_time or None, stock, stock),
            )
        except DatabaseError:
            return False, "Could not add the book due to a database error."
        log_operation("add book", _actor(), f"Added book {book_id} '{book_name}' (stock {stock})")
        return True, f"Book '{book_name}' (ID {book_id}) added with {stock} copies."

    def update_book(self, book_id, **changes):
        """Update allowed fields: book_name, auth, category, publisher, publish_time, num_storage."""
        book_id = _clean(book_id)
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        column_map = {
            "book_name": ("BookName", validator.validate_book_title),
            "auth": ("Auth", validator.validate_author),
            "category": ("Category", validator.validate_category),
            "publisher": ("Publisher", validator.validate_publisher),
        }
        assignments, params = [], []
        for key, value in changes.items():
            if key in column_map:
                column, check = column_map[key]
                text = _clean(value)
                ok, error = check(text)
                if not ok:
                    return False, error
                assignments.append(f"{column} = ?")
                params.append(text or None)
            elif key == "publish_time":
                text = _clean(value)
                ok, error = validator.validate_optional_date(text)
                if not ok:
                    return False, error
                assignments.append("PublishTime = ?")
                params.append(text or None)
            elif key == "num_storage":
                ok, error = validator.validate_stock(value)
                if not ok:
                    return False, error
                stock = validator.parse_int(value)
                assignments.append("NumStorage = ?")
                params.append(stock)
                assignments.append("NumCanBorrow = ?")
                params.append(stock)
            else:
                return False, f"Unknown field: {key}"
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(book_id)
        try:
            db_manager.execute_update(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update book", _actor(), f"Updated book {book_id}: {', '.join(changes.keys())}")
        return True, f"Book {book_id} updated successfully."

    def delete_book(self, book_id):
        book_id = _clean(book_id)
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        try:
            records = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book_id,)
            )[0]["c"]
            if records > 0:
                return False, "Cannot delete a book that has circulation records."
            db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("delete book", _actor(), f"Deleted book {book_id}")
        return True, f"Book {book_id} deleted."


book_service = BookService()
