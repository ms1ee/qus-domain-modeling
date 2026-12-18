"""Book catalogue management: CRUD, search, status and inventory fields."""
from typing import Optional

from models.entities import Book
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _text(value) -> str:
    return "" if value is None else str(value).strip()


class BookService:
    """Service methods do not check administrator rights; menus do."""

    def get_book_by_id(self, book_id) -> Optional[Book]:
        text = _text(book_id)
        if not text:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (text,))
        except DatabaseError as exc:
            log_error("GET_BOOK", str(exc))
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError as exc:
            log_error("LIST_BOOKS", str(exc))
            return []
        return [Book.from_row(row) for row in rows]

    def count_books(self) -> int:
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
            return int(rows[0]["c"]) if rows else 0
        except DatabaseError:
            return 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name, book_id, auth = _text(book_name), _text(book_id), _text(auth)
        category, publisher, publish_time = _text(category), _text(publisher), _text(publish_time)
        ok, msg = validator.validate_book_name(book_name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_author(auth)
        if not ok:
            return False, msg
        if category:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
        if publisher:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
        if publish_time:
            ok, msg = validator.validate_date(publish_time)
            if not ok:
                return False, msg
        ok, msg = validator.validate_stock(num_storage if num_storage not in (None, "") else 0)
        if not ok:
            return False, msg
        stock = validator.parse_stock(num_storage if num_storage not in (None, "") else 0)
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID '{book_id}' already exists. Use the update function to modify it."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category or None, publisher or None,
                 publish_time or None, stock, stock),
            )
        except DatabaseError:
            return False, "The book could not be saved due to a database error."
        log_operation("BOOK_ADD", "admin", f"book_id={book_id} stock={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with stock {stock}."

    def update_book(self, book_id, **fields):
        """Update any of: book_name, author, category, publisher, publish_time, num_storage."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        checks = {
            "book_name": ("BookName", validator.validate_book_name, False),
            "author": ("Auth", validator.validate_author, False),
            "category": ("Category", validator.validate_category, True),
            "publisher": ("Publisher", validator.validate_publisher, True),
            "publish_time": ("PublishTime", validator.validate_date, True),
        }
        assignments, params = [], []
        stock_increased = False
        for field, value in fields.items():
            if value is None:
                continue
            if field in checks:
                column, check, optional = checks[field]
                text = _text(value)
                if optional and text == "":
                    assignments.append(f"{column} = NULL")
                    continue
                ok, msg = check(text)
                if not ok:
                    return False, msg
                assignments.append(f"{column} = ?")
                params.append(text)
            elif field == "num_storage":
                stock = validator.parse_stock(value)
                if stock is None:
                    return False, f"Stock quantity must be a whole number between 0 and 100000."
                diff = stock - book.num_storage
                new_available = book.num_can_borrow + diff
                if new_available < 0:
                    return False, "Stock cannot be reduced below the number of copies currently available."
                if diff > 0:
                    stock_increased = True
                assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                params.extend([stock, new_available])
            else:
                return False, f"Unknown field '{field}'."
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(book.book_id)
        try:
            db_manager.execute_update(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "The update failed due to a database error."
        log_operation("BOOK_UPDATE", "admin", f"book_id={book.book_id} fields={sorted(fields)}")
        if stock_increased:
            from services.borrow_service import borrow_service  # local import avoids a cycle
            borrow_service.process_reservation_queue(book.book_id)
        return True, f"Book '{book.book_id}' updated successfully."

    def delete_book(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        try:
            active = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (book.book_id,),
            )
            if active and int(active[0]["c"]) > 0:
                return False, "This book is on loan or has reservations and cannot be deleted."
            db_manager.execute_transaction([
                ("DELETE FROM user_book WHERE BookId = ?", (book.book_id,)),
                ("DELETE FROM book WHERE BookId = ?", (book.book_id,)),
            ])
        except DatabaseError:
            return False, "The book could not be deleted due to a database error."
        log_operation("BOOK_DELETE", "admin", f"book_id={book.book_id}")
        return True, f"Book '{book.book_name}' (ID: {book.book_id}) deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list:
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions, params = [], []
        if title:
            escaped = title.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        if author:
            conditions.append("Auth = ?")
            params.append(author)
        if category:
            conditions.append("Category = ?")
            params.append(category)
        if book_id:
            conditions.append("BookId = ?")
            params.append(book_id)
        if publisher:
            conditions.append("Publisher = ?")
            params.append(publisher)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError as exc:
            log_error("SEARCH_BOOKS", str(exc))
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Return book details, current borrowers and the reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.BorrowState, ub.BookingState "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? ORDER BY ub.BorrowTime",
                (book.book_id,),
            )
        except DatabaseError as exc:
            log_error("BOOK_STATUS", str(exc))
            rows = []
        borrowers = [r for r in rows if int(r["BorrowState"] or 0) == 1]
        queue = sorted((r for r in rows if int(r["BookingState"] or 0) > 0),
                       key=lambda r: int(r["BookingState"]))
        return {"book": book, "borrowers": borrowers, "queue": queue}

    def get_low_stock_books(self, threshold: Optional[int] = None) -> list:
        from config.settings import LOW_STOCK_THRESHOLD
        limit = LOW_STOCK_THRESHOLD if threshold is None else threshold
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (limit,)
            )
        except DatabaseError as exc:
            log_error("LOW_STOCK", str(exc))
            return []
        return [Book.from_row(row) for row in rows]


book_service = BookService()
