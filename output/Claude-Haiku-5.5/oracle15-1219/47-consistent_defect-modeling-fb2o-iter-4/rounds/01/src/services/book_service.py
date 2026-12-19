"""Book management: CRUD, multi-condition search and inventory queries."""
from config.settings import LOW_STOCK_THRESHOLD
from models.entities import Book
from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

# API field name -> (database column, validator)
FIELD_RULES = {
    "book_name": ("BookName", validator.validate_book_title),
    "author": ("Auth", validator.validate_author),
    "category": ("Category", validator.validate_category),
    "publisher": ("Publisher", validator.validate_publisher),
    "publish_time": ("PublishTime", validator.validate_optional_date),
    "num_storage": ("NumStorage", validator.validate_non_negative_int),
}


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def _normalize(self, fields):
        """Validate API fields and convert them to database column values."""
        values = {}
        for key, value in fields.items():
            if key not in FIELD_RULES:
                raise BusinessError(f"Unknown book field: {key}")
            column, rule = FIELD_RULES[key]
            ok, error = rule(value)
            if not ok:
                raise BusinessError(error)
            if key == "num_storage":
                values[column] = int(str(value).strip())
            else:
                text = "" if value is None else str(value).strip()
                values[column] = text if text else None
        return values

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (bool success, str message)."""
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        bid = str(book_id).strip()
        try:
            values = self._normalize({
                "book_name": book_name,
                "author": auth,
                "category": category,
                "publisher": publisher,
                "publish_time": publish_time,
                "num_storage": num_storage,
            })
            stock = values["NumStorage"]
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is not None:
                    raise BusinessError("A book with this ID already exists.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (values["BookName"], bid, values["Auth"], values["Category"],
                     values["Publisher"], values["PublishTime"], stock, stock))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", auth_service.current_student_id(),
                      f"added book {bid} '{values['BookName']}' stock={stock}")
        return True, f"Book '{values['BookName']}' (ID: {bid}) added successfully with stock {stock}."

    def get_book_by_id(self, book_id):
        if book_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?",
                                            (str(book_id).strip(),))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other conditions are exact matches."""
        conditions, params = [], []
        if title and str(title).strip():
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(str(title).strip())}%")
        if author and str(author).strip():
            conditions.append("Auth = ?")
            params.append(str(author).strip())
        if category and str(category).strip():
            conditions.append("Category = ?")
            params.append(str(category).strip())
        if book_id and str(book_id).strip():
            conditions.append("BookId = ?")
            params.append(str(book_id).strip())
        if publisher and str(publisher).strip():
            conditions.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def update_book(self, book_id, **changes):
        """Update any of: book_name, author, category, publisher, publish_time, num_storage.

        Stock changes adjust the available quantity by the same delta. Returns (bool, str).
        """
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        bid = str(book_id).strip()
        if not changes:
            return False, "No changes were provided."
        try:
            values = self._normalize(changes)
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                if "NumStorage" in values:
                    new_stock = values["NumStorage"]
                    old_stock = int(row["NumStorage"])
                    booked = int(row["NumBookinged"])
                    if new_stock < booked:
                        raise BusinessError(
                            f"Stock cannot be lower than the {booked} reader(s) waiting in the reservation queue.")
                    new_available = int(row["NumCanBorrow"]) + (new_stock - old_stock)
                    if new_available < 0:
                        raise BusinessError(
                            "Stock cannot be reduced below the number of copies currently on loan.")
                    values["NumCanBorrow"] = new_available
                assignments = ", ".join(f"{column} = ?" for column in values)
                conn.execute(f"UPDATE book SET {assignments} WHERE BookId = ?",
                             tuple(values.values()) + (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", auth_service.current_student_id(),
                      f"updated book {bid}: {', '.join(changes)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, str)."""
        bid = str(book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise BusinessError("Book not found.")
                count = conn.execute("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?",
                                     (bid,)).fetchone()["c"]
                if count:
                    raise BusinessError("This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", auth_service.current_student_id(), f"deleted book {bid}")
        return True, "Book deleted successfully."

    def count_books(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
            return int(rows[0]["c"])
        except DatabaseError:
            return 0

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]


book_service = BookService()
