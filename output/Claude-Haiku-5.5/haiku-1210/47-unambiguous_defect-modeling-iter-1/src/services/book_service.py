"""Book information management: CRUD, search, status and inventory fields."""
from typing import List, Optional

from models.entities import Book, circulation_entry
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _optional_text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def _validate_fields(self, book_name, book_id, auth, category, publisher, publish_time):
        checks = (
            validator.validate_book_title(book_name),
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

    def get_book_by_id(self, book_id) -> Optional[Book]:
        if book_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> List[Book]:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def count_books(self) -> int:
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
            return rows[0]["cnt"] if rows else 0
        except DatabaseError:
            return 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        ok, msg = self._validate_fields(book_name, book_id, auth, category, publisher, publish_time)
        if not ok:
            return False, msg
        ok, msg = validator.validate_non_negative_int(num_storage)
        if not ok:
            return False, msg
        stock = int(str(num_storage).strip())
        bid = str(book_id).strip()
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use the update function to change its information."
        title = str(book_name).strip()
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    title,
                    bid,
                    str(auth).strip(),
                    _optional_text(category),
                    _optional_text(publisher),
                    _optional_text(publish_time),
                    stock,
                    stock,
                ),
            )
        except DatabaseError:
            return False, "Could not save the book because of a database error."
        log_operation("BOOK_ADD", auth_service.actor_id(), f"book={bid} stock={stock}")
        return True, f"Book '{title}' (ID {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, **changes):
        """Update allowed fields. Stock changes shift the available count by the same delta."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        if not changes:
            return False, "No changes were provided."
        value_checks = {
            "book_name": validator.validate_book_title,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_publish_time,
        }
        assignments, params = [], []
        new_stock = None
        for field, value in changes.items():
            if field not in UPDATABLE_FIELDS:
                return False, f"Field '{field}' cannot be updated."
            if field == "num_storage":
                ok, msg = validator.validate_non_negative_int(value)
                if not ok:
                    return False, msg
                new_stock = int(str(value).strip())
                continue
            ok, msg = value_checks[field](value)
            if not ok:
                return False, msg
            if field in ("category", "publisher", "publish_time"):
                db_value = _optional_text(value)
            else:
                db_value = str(value).strip()
            assignments.append(f"{UPDATABLE_FIELDS[field]} = ?")
            params.append(db_value)
        if new_stock is not None:
            delta = new_stock - book.num_storage
            new_available = book.num_can_borrow + delta
            if new_available < 0:
                on_loan = book.num_storage - book.num_can_borrow
                return False, f"Stock cannot be reduced to {new_stock}: {on_loan} copy(ies) are currently on loan."
            assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
            params.extend([new_stock, new_available])
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(book.book_id)
        try:
            db_manager.execute_update(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        updated = self.get_book_by_id(book.book_id)
        log_operation("BOOK_UPDATE", auth_service.actor_id(), f"book={book.book_id}")
        if updated is None:
            return False, "Book could not be re-read after the update."
        return True, (
            f"Book '{updated.book_name}' (ID {updated.book_id}) updated successfully. "
            f"Stock: {updated.num_storage}, available: {updated.num_can_borrow}."
        )

    def delete_book(self, book_id):
        """Delete a book only when no copy is on loan and no reservation is pending."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        try:
            rows = db_manager.execute_query(
                "SELECT SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END) AS on_loan, "
                "SUM(CASE WHEN BookingState > 0 THEN 1 ELSE 0 END) AS reserved "
                "FROM user_book WHERE BookId = ?",
                (book.book_id,),
            )
            on_loan = (rows[0]["on_loan"] or 0) if rows else 0
            reserved = (rows[0]["reserved"] or 0) if rows else 0
            if on_loan:
                return False, f"Cannot delete: {on_loan} copy(ies) are currently on loan."
            if reserved:
                return False, f"Cannot delete: {reserved} reservation(s) are still pending."
            with db_manager.transaction() as conn:
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (book.book_id,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (book.book_id,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("BOOK_DELETE", auth_service.actor_id(), f"book={book.book_id}")
        return True, f"Book '{book.book_name}' (ID {book.book_id}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> List[Book]:
        """Multi-condition search. Conditions that are provided are combined with AND."""
        conditions, params = [], []
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title.strip())}%")
        if author:
            conditions.append("Auth = ? COLLATE NOCASE")
            params.append(author.strip())
        if category:
            conditions.append("Category = ? COLLATE NOCASE")
            params.append(category.strip())
        if book_id:
            conditions.append("BookId = ?")
            params.append(book_id.strip())
        if publisher:
            conditions.append("Publisher = ? COLLATE NOCASE")
            params.append(publisher.strip())
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Return book details with its current loans and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookId = ? AND (ub.BorrowState = 1 OR ub.BookingState > 0) "
                "ORDER BY ub.BookingState ASC, ub.BorrowTime ASC",
                (book.book_id,),
            )
        except DatabaseError:
            rows = []
        entries = [circulation_entry(row) for row in rows]
        return {
            "book": book,
            "loans": [e for e in entries if e["borrowed"]],
            "reservations": [e for e in entries if not e["borrowed"] and e["queue_position"] > 0],
        }


book_service = BookService()
