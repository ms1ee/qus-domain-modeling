"""Book information management: CRUD, search and inventory maintenance."""
from utils.database import (
    DatabaseError,
    TransactionAbort,
    db_manager,
    fetch_one,
)
from utils.logger import log_operation
from utils.validators import validator


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def get_book_by_id(self, book_id):
        bid = validator.clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a new book. Duplicate book IDs are rejected."""
        name = validator.clean(book_name)
        bid = validator.clean(book_id)
        author = validator.clean(auth)
        cat = validator.clean(category) or None
        pub = validator.clean(publisher) or None
        ptime_raw = validator.clean(publish_time) or None
        qty_text = validator.clean(num_storage) or "0"

        checks = (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_optional_text(cat, "Category", validator.CATEGORY_MAX),
            validator.validate_optional_text(pub, "Publisher", validator.PUBLISHER_MAX),
            validator.validate_optional_date(ptime_raw),
            validator.validate_quantity(qty_text),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        ptime = validator.normalize_date(ptime_raw) if ptime_raw else None
        if self.get_book_by_id(bid) is not None:
            return False, "A book with this ID already exists. Use 'update book' to modify it."

        quantity = int(qty_text)
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, quantity, quantity),
            )
        except DatabaseError:
            return False, "Could not save the book due to a database error."
        log_operation("add_book", "admin", f"book_id={bid} stock={quantity}")
        return True, f"Book '{name}' ({bid}) added successfully with {quantity} copies."

    def update_book(self, book_id, updates):
        """Update book fields. Keys: book_name, auth, category, publisher, publish_time, num_storage.

        num_storage is the total number of copies; copies currently on loan are kept out of stock.
        """
        bid = validator.clean(book_id)
        if not updates:
            return False, "No changes were provided."
        columns = {
            "book_name": "BookName",
            "auth": "Auth",
            "category": "Category",
            "publisher": "Publisher",
            "publish_time": "PublishTime",
            "num_storage": "NumStorage",
        }
        for key, value in updates.items():
            if key not in columns:
                return False, f"Unknown field: {key}"
            if key == "book_name":
                ok, error = validator.validate_book_title(value)
            elif key == "auth":
                ok, error = validator.validate_author(value)
            elif key == "category":
                ok, error = validator.validate_optional_text(value, "Category", validator.CATEGORY_MAX)
            elif key == "publisher":
                ok, error = validator.validate_optional_text(value, "Publisher", validator.PUBLISHER_MAX)
            elif key == "publish_time":
                ok, error = validator.validate_optional_date(value)
            else:
                ok, error = validator.validate_quantity(value)
            if not ok:
                return False, error

        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAbort("Book not found.")
                assignments, params = [], []
                if "num_storage" in updates:
                    new_total = int(validator.clean(updates["num_storage"]))
                    loans = fetch_one(
                        conn,
                        "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                        (bid,),
                    )["cnt"]
                    if new_total < loans:
                        raise TransactionAbort(
                            f"Total copies cannot be lower than the {loans} copy(ies) currently on loan."
                        )
                    if new_total < int(book["NumBookinged"] or 0):
                        raise TransactionAbort(
                            f"Total copies cannot be lower than the {book['NumBookinged']} pending reservation(s)."
                        )
                    new_stock = new_total - loans
                    assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([new_stock, new_stock])
                for key, column in columns.items():
                    if key == "num_storage" or key not in updates:
                        continue
                    value = validator.clean(updates[key])
                    if key == "publish_time" and value:
                        value = validator.normalize_date(value)
                    assignments.append(f"{column} = ?")
                    params.append(value if value else None)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params
                )
        except TransactionAbort as exc:
            return False, exc.message
        except DatabaseError:
            return False, "Could not update the book due to a database error."
        log_operation("update_book", "admin", f"book_id={bid} fields={sorted(updates)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book only when no copies are on loan and no reservations are pending."""
        bid = validator.clean(book_id)
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAbort("Book not found.")
                loans = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )["cnt"]
                if loans:
                    raise TransactionAbort(f"Cannot delete: {loans} copy(ies) are currently on loan.")
                reservations = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                )["cnt"]
                if reservations:
                    raise TransactionAbort(
                        f"Cannot delete: {reservations} reservation(s) are pending for this book."
                    )
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except TransactionAbort as exc:
            return False, exc.message
        except DatabaseError:
            return False, "Could not delete the book due to a database error."
        log_operation("delete_book", "admin", f"book_id={bid}")
        return True, f"Book '{book['BookName']}' ({bid}) deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a partial match; other fields are exact matches."""
        conditions, params = [], []
        keyword = validator.clean(title)
        if keyword:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(keyword)}%")
        if validator.clean(author):
            conditions.append("Auth = ?")
            params.append(validator.clean(author))
        if validator.clean(category):
            conditions.append("Category = ?")
            params.append(validator.clean(category))
        if validator.clean(book_id):
            conditions.append("BookId = ?")
            params.append(validator.clean(book_id))
        if validator.clean(publisher):
            conditions.append("Publisher = ?")
            params.append(validator.clean(publisher))
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def get_all_books(self):
        return self.search_books()

    def get_book_status(self, book_id):
        """Return book details with current loans and the reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book["BookId"],),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book["BookId"],),
        )
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
