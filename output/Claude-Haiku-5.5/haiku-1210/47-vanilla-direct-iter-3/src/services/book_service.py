"""Book catalogue management, search and inventory maintenance."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_one
from utils.logger import log_operation
from utils.validators import validator

BOOK_FIELD_MAP = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 parameters. Returns (bool success, str message)."""
        book_name, book_id, auth = _clean(book_name), _clean(book_id), _clean(auth)
        category, publisher, publish_time = _clean(category), _clean(publisher), _clean(publish_time)
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ]
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
        for ok, error in checks:
            if not ok:
                return False, error
        stock_value = 0 if num_storage is None else num_storage
        ok, error = validator.validate_non_negative_int(stock_value)
        if not ok:
            return False, error
        stock = int(str(stock_value).strip())
        try:
            if self.get_book_by_id(book_id) is not None:
                return False, f"Book ID '{book_id}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError:
            return False, "Adding the book failed because of a database error."
        log_operation("BOOK_ADD", _actor(), f"added book '{book_id}' ('{book_name}')")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        if book_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def update_book(self, book_id, **changes):
        """Update any of: book_name, auth, category, publisher, publish_time, num_storage."""
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        rules = {
            "book_name": validator.validate_book_name,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
        }
        assignments, params = [], []
        new_stock = None
        for key, value in changes.items():
            if key not in BOOK_FIELD_MAP:
                return False, f"Unknown book field '{key}'."
            if value is None:
                continue
            text = _clean(value)
            if key == "num_storage":
                ok, error = validator.validate_non_negative_int(text if text is not None else "")
                if not ok:
                    return False, error
                new_stock = int(text)
            elif key == "publish_time":
                if text is not None:
                    ok, error = validator.validate_date(text)
                    if not ok:
                        return False, error
                assignments.append("PublishTime = ?")
                params.append(text)
            else:
                ok, error = rules[key](text)
                if not ok:
                    return False, error
                assignments.append(f"{BOOK_FIELD_MAP[key]} = ?")
                params.append(text)
        if not assignments and new_stock is None:
            return False, "No changes specified."
        try:
            with db_manager.transaction() as cur:
                if new_stock is not None:
                    current = fetch_one(cur, "SELECT NumStorage, NumCanBorrow, NumBookinged "
                                             "FROM book WHERE BookId = ?", (book_id,))
                    if current is None:
                        return False, "Book not found."
                    on_loan = current["NumStorage"] - current["NumCanBorrow"]
                    if new_stock < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if new_stock < current["NumBookinged"]:
                        return False, (f"Stock cannot be lower than the {current['NumBookinged']} "
                                       "pending reservation(s).")
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_stock, new_stock - on_loan]
                cur.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                            tuple(params) + (book_id,))
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("BOOK_UPDATE", _actor(), f"updated book '{book_id}'")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. The menu confirms first."""
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        try:
            count = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book_id,))[0]["c"]
            if count:
                return False, "Cannot delete: this book has circulation records (loans, returns or reservations)."
            db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("BOOK_DELETE", _actor(), f"deleted book '{book_id}'")
        return True, f"Book '{book_id}' deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy (partial) match; other fields are exact."""
        conditions, params = [], []
        if _clean(title):
            escaped = _clean(title).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            if _clean(value):
                conditions.append(f"{column} = ?")
                params.append(_clean(value))
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []

    def reconcile_inventory(self, book_id):
        """Recalculate available and reserved counts from circulation records."""
        try:
            with db_manager.transaction() as cur:
                book = fetch_one(cur, "SELECT NumStorage FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                on_loan = fetch_one(cur, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                                    (book_id,))["c"]
                reserved = fetch_one(cur, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0",
                                     (book_id,))["c"]
                if on_loan > book["NumStorage"]:
                    return False, "Inventory mismatch: more loans than stock. Correct the stock quantity first."
                cur.execute("UPDATE book SET NumCanBorrow = ?, NumBookinged = ? WHERE BookId = ?",
                            (book["NumStorage"] - on_loan, reserved, book_id))
        except DatabaseError:
            return False, "Inventory recalculation failed because of a database error."
        log_operation("INVENTORY_RECONCILE", _actor(), f"recalculated inventory for '{book_id}'")
        return True, "Inventory recalculated from circulation records."


book_service = BookService()
