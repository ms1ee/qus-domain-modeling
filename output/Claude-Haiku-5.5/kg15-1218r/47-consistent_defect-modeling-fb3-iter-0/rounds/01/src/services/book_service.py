"""Book catalogue management: CRUD, search, inventory and book status."""
from services.user_service import _clean
from utils.dates import due_date, is_overdue
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation, get_session_user
from utils.validators import validator, first_error


class BookService:
    _UPDATABLE = ("BookName", "Auth", "Category", "Publisher", "PublishTime", "NumStorage")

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

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        if num_storage is None or _clean(num_storage) == "":
            num_storage = 0
        err = first_error([
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_optional_text(category, "Category", 10),
            validator.validate_optional_text(publisher, "Publisher", 30),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(num_storage, "Stock quantity"),
        ])
        if err:
            return False, err
        title = _clean(book_name)
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is not None:
            return False, "A book with this ID already exists."
        stock = int(_clean(num_storage))
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (title, bid, _clean(auth), _clean(category) or None,
                 _clean(publisher) or None, _clean(publish_time) or None, stock, stock),
            )
        except DatabaseError:
            return False, "Could not save the book. Please try again."
        log_operation("book_add", get_session_user(), f"Added book {bid} '{title}' x{stock}")
        return True, f"Book '{title}' (ID: {bid}) added with {stock} copies."

    def _check_field(self, key, value):
        if key == "BookName":
            return validator.validate_book_name(value)
        if key == "Auth":
            return validator.validate_author(value)
        if key == "Category":
            return validator.validate_optional_text(value, "Category", 10)
        if key == "Publisher":
            return validator.validate_optional_text(value, "Publisher", 30)
        if key == "PublishTime":
            return validator.validate_optional_date(value)
        if key == "NumStorage":
            return validator.validate_non_negative_int(value, "Stock quantity")
        return False, f"Field '{key}' cannot be updated."

    def update_book(self, book_id, updates):
        """Update whitelisted fields of a book. updates is a dict of column -> value."""
        bid = _clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        if not updates:
            return False, "No changes were specified."
        for key, value in updates.items():
            ok, msg = self._check_field(key, value)
            if not ok:
                return False, msg
        normalized = {}
        for key, value in updates.items():
            if key == "NumStorage":
                normalized[key] = int(_clean(value))
            elif key == "PublishTime":
                normalized[key] = _clean(value) or None
            else:
                normalized[key] = _clean(value) or None if key != "BookName" and key != "Auth" else _clean(value)
        try:
            with db_manager.transaction() as conn:
                current = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not current:
                    return False, "Book not found."
                current = current[0]
                sets = [f"{k} = ?" for k in normalized]
                params = list(normalized.values())
                if "NumStorage" in normalized:
                    new_stock = normalized["NumStorage"]
                    loaned = int(current["NumStorage"]) - int(current["NumCanBorrow"])
                    if new_stock < loaned:
                        return False, f"Stock cannot be below the {loaned} copies currently on loan."
                    if new_stock < int(current["NumBookinged"] or 0):
                        return False, "Stock cannot be below the number of active reservations."
                    sets.append("NumCanBorrow = ?")
                    params.append(new_stock - loaned)
                db_manager.tx_update(
                    conn,
                    f"UPDATE book SET {', '.join(sets)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(params + [bid]),
                )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("book_update", get_session_user(), f"Updated book {bid}: {', '.join(normalized)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        try:
            records = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,))
            if int(records[0]["cnt"]) > 0:
                return False, "Cannot delete: this book has circulation records."
            db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("book_delete", get_session_user(), f"Deleted book {bid} '{book['BookName']}'")
        return True, f"Book '{book['BookName']}' (ID: {bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; the other fields are exact matches."""
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{_clean(title)}%")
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
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None."""
        bid = _clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime", (bid,))
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState", (bid,))
        except DatabaseError:
            return None
        for loan in loans:
            loan["DueDate"] = due_date(loan["BorrowTime"])
            loan["Overdue"] = is_overdue(loan["BorrowTime"])
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
