"""Book catalogue service: CRUD, multi-condition search, status and inventory."""
from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation
from utils.validators import validator

UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
}


def _text(value):
    return "" if value is None else str(value).strip()


def _escape_like(term):
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Provides book CRUD and search. Inventory columns are kept consistent with loans."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        book_name = _text(book_name)
        book_id = _text(book_id)
        auth = _text(auth)
        category = _text(category) or None
        publisher = _text(publisher) or None
        publish_time = _text(publish_time) or None

        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category or ""),
            validator.validate_publisher(publisher or ""),
            validator.validate_stock("0" if num_storage is None or _text(num_storage) == "" else _text(num_storage)),
        ]
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
        for ok, message in checks:
            if not ok:
                return False, message
        stock = 0 if num_storage is None or _text(num_storage) == "" else int(_text(num_storage))

        try:
            if self.get_book_by_id(book_id) is not None:
                return False, "Book ID already exists. Update the existing record or use a different ID."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError:
            return False, "Could not add the book because of a database error."
        log_operation("ADD_BOOK", auth_service.operator_id(), f"Added '{book_name}' ({book_id}), stock={stock}")
        return True, f"Book '{book_name}' ({book_id}) added successfully with stock {stock}."

    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return dict(rows[0]) if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches. Empty conditions are ignored."""
        conditions, params = [], []
        if _text(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_text(title))}%")
        if _text(author):
            conditions.append("Auth = ?")
            params.append(_text(author))
        if _text(category):
            conditions.append("Category = ?")
            params.append(_text(category))
        if _text(book_id):
            conditions.append("BookId = ?")
            params.append(_text(book_id))
        if _text(publisher):
            conditions.append("Publisher = ?")
            params.append(_text(publisher))
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def update_book(self, book_id, **fields):
        """Update book fields. Supported keys: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = _text(book_id)
        unknown = set(fields) - set(UPDATABLE_COLUMNS) - {"num_storage"}
        if unknown:
            return False, f"Unknown field(s): {', '.join(sorted(unknown))}"
        validators = {
            "book_name": validator.validate_book_title,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_date,
            "num_storage": validator.validate_stock,
        }
        for key, value in fields.items():
            ok, message = validators[key](_text(value) if key != "publish_time" else value)
            if not ok:
                return False, message

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                assignments, params = [], []
                for key, column in UPDATABLE_COLUMNS.items():
                    if key in fields:
                        value = _text(fields[key]) or None
                        assignments.append(f"{column} = ?")
                        params.append(value)
                if "num_storage" in fields:
                    new_total = int(_text(fields["num_storage"]))
                    loaned = conn.execute(
                        "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                    ).fetchone()["cnt"]
                    if new_total < loaned:
                        return False, f"Total stock cannot be below the {loaned} copies currently on loan."
                    if new_total < int(row["NumBookinged"] or 0):
                        return False, "Total stock cannot be below the number of active reservations."
                    shelf = new_total - loaned
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [shelf, shelf]
                if not assignments:
                    return False, "No changes were provided."
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params + [bid]))
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_BOOK", auth_service.operator_id(), f"Updated book {bid}: {sorted(fields)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Books with active loans or reservations cannot be deleted."""
        bid = _text(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                ).fetchone()["cnt"]
                if active:
                    return False, f"Book has {active} active loan(s) or reservation(s) and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_BOOK", auth_service.operator_id(), f"Deleted book {bid}")
        return True, f"Book '{row['BookName']}' ({bid}) deleted successfully."

    def get_book_status(self, book_id):
        """Return book details with active loans and the reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book["BookId"],),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book["BookId"],),
            )
        except DatabaseError:
            return None
        return {
            "book": book,
            "total_copies": int(book["NumStorage"] or 0) + len(loans),
            "loans": loans,
            "reservations": reservations,
        }


book_service = BookService()
