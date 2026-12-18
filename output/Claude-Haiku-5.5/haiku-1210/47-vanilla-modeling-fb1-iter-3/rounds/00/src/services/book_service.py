"""Book catalogue management: CRUD, multi-condition search and inventory fields."""
from models.entities import Book
from services.auth_service import auth_service
from utils.database import DB_ERRORS, db_manager, execute, fetch
from utils.logger import log_error, log_operation
from utils.validators import to_text, validator

BOOK_FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        book_name = to_text(book_name)
        book_id = to_text(book_id)
        auth = to_text(auth)
        category = to_text(category) or None
        publisher = to_text(publisher) or None
        publish_time = to_text(publish_time) or None
        stock_text = "0" if num_storage in (None, "") else to_text(num_storage)

        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_stock(stock_text),
        ]
        if publish_time:
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg

        stock = int(stock_text)
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID '{book_id}' already exists."
        affected = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
        )
        if affected != 1:
            return False, "Failed to add the book due to a database error."
        log_operation("add_book", auth_service.current_user_id, f"Added book '{book_id}' ({book_name})")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (to_text(book_id),))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches. Conditions are ANDed."""
        conditions = []
        params = []
        title_text = to_text(title)
        if title_text:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append("%" + _escape_like(title_text) + "%")
        for value, column in ((author, "Auth"), (category, "Category"), (book_id, "BookId"), (publisher, "Publisher")):
            text = to_text(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def update_book(self, book_id, **fields):
        bid = to_text(book_id)
        values = {}
        for key, value in fields.items():
            if key not in BOOK_FIELD_COLUMNS:
                return False, f"Unknown field '{key}'."
            text = to_text(value)
            if key == "book_name":
                ok, msg = validator.validate_book_name(text)
            elif key == "auth":
                ok, msg = validator.validate_author(text)
            elif key == "category":
                ok, msg = validator.validate_category(text)
            elif key == "publisher":
                ok, msg = validator.validate_publisher(text)
            elif key == "publish_time":
                ok, msg = validator.validate_optional_date(text)
            else:
                ok, msg = validator.validate_stock(text)
            if not ok:
                return False, msg
            values[key] = text

        def _tx(conn):
            rows = fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if not rows:
                return False, "Book not found."
            row = rows[0]
            assignments = []
            params = []
            for key, text in values.items():
                if key == "num_storage":
                    continue
                assignments.append(f"{BOOK_FIELD_COLUMNS[key]} = ?")
                params.append(text or None)
            if "num_storage" in values:
                new_storage = int(values["num_storage"])
                on_loan = row["NumStorage"] - row["NumCanBorrow"]
                if new_storage < on_loan:
                    return False, f"Stock cannot be lower than the {on_loan} copy/copies currently on loan."
                if new_storage < row["NumBookinged"]:
                    return False, f"Stock cannot be lower than the {row['NumBookinged']} pending reservation(s)."
                assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                params += [new_storage, new_storage - on_loan]
            if not assignments:
                return False, "No changes were provided."
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            params.append(bid)
            execute(conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
            return True, f"Book '{bid}' updated successfully."

        try:
            ok, msg = db_manager.run_transaction(_tx)
        except DB_ERRORS as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        if ok:
            log_operation("update_book", auth_service.current_user_id, f"Updated book '{bid}': {', '.join(values) or 'none'}")
        return ok, msg

    def delete_book(self, book_id):
        """Delete a book. Only allowed when the book has no circulation records."""
        bid = to_text(book_id)

        def _tx(conn):
            if not fetch(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                return False, "Book not found."
            count = fetch(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))[0]["c"]
            if count:
                return False, "Cannot delete this book: it has circulation records (borrow, return or reservation history)."
            execute(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
            return True, f"Book '{bid}' has been deleted."

        try:
            ok, msg = db_manager.run_transaction(_tx)
        except DB_ERRORS as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."
        if ok:
            log_operation("delete_book", auth_service.current_user_id, f"Deleted book '{bid}'")
        return ok, msg


book_service = BookService()
