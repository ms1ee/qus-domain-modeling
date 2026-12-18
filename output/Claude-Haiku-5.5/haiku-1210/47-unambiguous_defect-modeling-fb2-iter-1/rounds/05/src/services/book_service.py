"""Book information management: CRUD, search and inventory fields."""
from models.book import Book
from services.auth_service import auth_service
from utils.database import db_manager
from utils.errors import BusinessRuleError, DatabaseError
from utils.logger import log_operation
from utils.validators import first_error, validator

FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _actor() -> str:
    current = auth_service.current_user
    return current.student_id if current else "system"


class BookService:
    def get_book_by_id(self, book_id) -> Book | None:
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list[Book]:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list[Book]:
        """Multi-condition search: title is fuzzy, other fields are exact matches."""
        conditions: list[str] = []
        params: list = []
        t = _clean(title)
        if t:
            conditions.append("BookName LIKE ?")
            params.append(f"%{t}%")
        for column, value in (("Auth", author), ("Category", category), ("BookId", book_id), ("Publisher", publisher)):
            text = _clean(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        if not conditions:
            return []
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        pub_time = _clean(publish_time)
        stock = _clean(num_storage) or "0"
        err = first_error(
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_time),
            validator.validate_stock(stock),
        )
        if err:
            return False, err
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use the update function to change its information."
        stock_value = int(stock)
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat or None, pub or None, pub_time or None, stock_value, stock_value),
            )
        except DatabaseError:
            return False, "Could not add the book (database error or duplicate ID)."
        log_operation("ADD_BOOK", _actor(), f"book_id={bid} title={name} stock={stock_value}")
        return True, f"Book '{name}' ({bid}) added with {stock_value} copies."

    def update_book(self, book_id, **changes) -> tuple[bool, str]:
        bid = _clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        updates: dict = {}
        for key, raw in changes.items():
            if raw is None:
                continue
            if key not in FIELD_COLUMNS:
                return False, f"Unknown book field: {key}."
            text = _clean(raw)
            if key == "book_name":
                ok, err = validator.validate_book_name(text)
            elif key == "auth":
                ok, err = validator.validate_author(text)
            elif key == "category":
                ok, err = validator.validate_category(text)
            elif key == "publisher":
                ok, err = validator.validate_publisher(text)
            elif key == "publish_time":
                ok, err = validator.validate_optional_date(text)
            else:
                ok, err = validator.validate_stock(text)
            if not ok:
                return False, err
            if key == "num_storage":
                updates[key] = int(text)
            elif key in ("category", "publisher", "publish_time"):
                updates[key] = text or None
            else:
                updates[key] = text
        if not updates:
            return False, "No changes were provided."

        sets: list[str] = []
        params: list = []
        if "num_storage" in updates:
            new_stock = updates["num_storage"]
            delta = new_stock - book.num_storage
            new_available = book.num_can_borrow + delta
            if new_available < 0:
                return False, (
                    f"Stock cannot be reduced below the {book.num_storage - book.num_can_borrow} "
                    "copy/copies currently on loan."
                )
            sets.append("NumStorage = ?")
            params.append(new_stock)
            sets.append("NumCanBorrow = ?")
            params.append(new_available)
        for key, value in updates.items():
            if key == "num_storage":
                continue
            sets.append(f"{FIELD_COLUMNS[key]} = ?")
            params.append(value)
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(bid)
        try:
            db_manager.execute_update(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", tuple(params))
        except DatabaseError:
            return False, "Could not update the book (database error)."
        log_operation("UPDATE_BOOK", _actor(), f"book_id={bid} fields={sorted(updates)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id) -> tuple[bool, str]:
        bid = _clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as tx:
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                )[0]["c"]
                if active:
                    raise BusinessRuleError(
                        "This book has active loans or reservations and cannot be deleted yet."
                    )
                tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Could not delete the book due to a database error."
        log_operation("DELETE_BOOK", _actor(), f"book_id={bid} title={book.book_name}")
        return True, f"Book '{book.book_name}' ({bid}) deleted."


book_service = BookService()
