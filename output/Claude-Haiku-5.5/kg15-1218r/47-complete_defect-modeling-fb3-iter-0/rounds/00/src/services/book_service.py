"""Book management: CRUD operations and multi-condition search."""
from models.book import Book
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_operation
from utils.validators import normalize, validator

TEXT_FIELDS = {
    "book_name": ("BookName", validator.validate_book_name),
    "auth": ("Auth", validator.validate_author),
    "category": ("Category", lambda v: validator.validate_category(v, required=False)),
    "publisher": ("Publisher", lambda v: validator.validate_publisher(v, required=False)),
    "publish_time": ("PublishTime", lambda v: validator.validate_date(v, required=False)),
}


class BookService:
    """Operations on book records and their inventory."""

    def get_book_by_id(self, book_id):
        bid = normalize(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all its details. Returns (bool success, str message)."""
        name = normalize(book_name)
        bid = normalize(book_id)
        author = normalize(auth)
        cat = normalize(category) or None
        pub = normalize(publisher) or None
        pt = normalize(publish_time) or None

        for ok, msg in (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat, required=False),
            validator.validate_publisher(pub, required=False),
            validator.validate_date(pt, required=False),
        ):
            if not ok:
                return False, msg
        ok, msg = validator.validate_non_negative_int(num_storage, "Stock quantity")
        if not ok:
            return False, msg
        stock = int(normalize(num_storage))

        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, pt, stock, stock),
            )
        except DB_ERRORS:
            return False, "Failed to add the book because of a database error."
        log_operation("ADD_BOOK", auth_service.actor_id(), f"{bid} '{name}' copies={stock}")
        return True, f"Book '{name}' (ID {bid}) added successfully with {stock} cop{'y' if stock == 1 else 'ies'}."

    def update_book(self, book_id, **changes):
        """Update book fields. Accepted keys: book_name, auth, category, publisher,
        publish_time, num_storage. Returns (bool success, str message)."""
        bid = normalize(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."

        assignments, params, labels = [], [], []
        new_total = None
        for key, raw in changes.items():
            if raw is None:
                continue
            if key == "num_storage":
                ok, msg = validator.validate_non_negative_int(raw, "Stock quantity")
                if not ok:
                    return False, msg
                new_total = int(normalize(raw))
                labels.append("stock")
            elif key in TEXT_FIELDS:
                column, checker = TEXT_FIELDS[key]
                value = normalize(raw)
                ok, msg = checker(value)
                if not ok:
                    return False, msg
                assignments.append(f"{column} = ?")
                params.append(value or None)
                labels.append(key)
            else:
                return False, f"Field '{key}' cannot be updated."
        if not labels:
            return False, "No changes were provided."

        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_in(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessRuleError("Book not found.")
                current = Book.from_row(rows[0])
                if new_total is not None:
                    loaned = current.loaned_copies
                    if new_total < loaned:
                        raise BusinessRuleError(
                            f"Total stock cannot be lower than the {loaned} copies currently on loan.")
                    if new_total < current.num_booked:
                        raise BusinessRuleError(
                            f"Total stock cannot be lower than the {current.num_booked} active reservations.")
                    assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([new_total, new_total - loaned])
                db_manager.update_in(
                    conn,
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    f"WHERE BookId = ?",
                    params + [bid],
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_BOOK", auth_service.actor_id(), f"{bid}: {', '.join(labels)}")
        return True, f"Book '{bid}' updated successfully ({', '.join(labels)})."

    def delete_book(self, book_id):
        """Delete a book and its history. Refuses if copies are on loan or reserved."""
        bid = normalize(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        active = db_manager.scalar(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (bid,),
        )
        if active:
            return False, "This book has active loans or reservations and cannot be deleted."
        try:
            with db_manager.transaction() as conn:
                db_manager.update_in(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.update_in(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DB_ERRORS:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_BOOK", auth_service.actor_id(), f"deleted {bid}")
        return True, f"Book '{bid}' has been deleted."

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search (conditions are combined with AND).

        title: fuzzy match (contains). author, category, publisher, book_id: exact match.
        With no conditions, all books are returned.
        """
        conditions, params = [], []
        if normalize(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{normalize(title)}%")
        if normalize(author):
            conditions.append("Auth = ?")
            params.append(normalize(author))
        if normalize(category):
            conditions.append("Category = ?")
            params.append(normalize(category))
        if normalize(publisher):
            conditions.append("Publisher = ?")
            params.append(normalize(publisher))
        if normalize(book_id):
            conditions.append("BookId = ?")
            params.append(normalize(book_id))

        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]


book_service = BookService()
