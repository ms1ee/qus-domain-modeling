"""Book information management and inventory maintenance."""
from typing import List, Optional

from models.book import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_all, fetch_count, fetch_one
from utils.logger import log_operation
from utils.validators import validator

UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def sync_inventory(conn, book_id: str) -> None:
    """Recalculate NumCanBorrow and NumBookinged from circulation records."""
    book = fetch_one(conn, "SELECT NumStorage FROM book WHERE BookId = ?", (book_id,))
    if book is None:
        return
    borrowed = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,))
    booked = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (book_id,))
    can_borrow = max(int(book["NumStorage"] or 0) - borrowed, 0)
    conn.execute(
        "UPDATE book SET NumCanBorrow = ?, NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (can_borrow, booked, book_id),
    )


def renumber_queue(conn, book_id: str) -> None:
    """Make reservation queue positions contiguous (1..n) in first-come order."""
    rows = fetch_all(
        conn,
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState, rowid",
        (book_id,),
    )
    for index, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
            (index, row["StudentId"], book_id),
        )


def _actor() -> str:
    user = auth_service.current_user
    return user.student_id if user else "system"


def _opt(value) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        book_name = _opt(book_name) or ""
        book_id = _opt(book_id) or ""
        auth = _opt(auth) or ""
        category = _opt(category)
        publisher = _opt(publisher)
        publish_time = _opt(publish_time)
        stock_text = str(num_storage if num_storage not in (None, "") else 0).strip()

        ok, err = validator.validate_book_name(book_name)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(book_id)
        if not ok:
            return False, err
        ok, err = validator.validate_author(auth)
        if not ok:
            return False, err
        ok, err = validator.validate_category(category)
        if not ok:
            return False, err
        ok, err = validator.validate_publisher(publisher)
        if not ok:
            return False, err
        if publish_time is not None:
            ok, err = validator.validate_date(publish_time)
            if not ok:
                return False, err
        ok, err = validator.validate_stock(stock_text)
        if not ok:
            return False, err
        stock = int(stock_text)
        if self.get_book_by_id(book_id) is not None:
            return False, "This book ID already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", _actor(), f"added book {book_id}: {book_name}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id) -> Optional[Book]:
        book_id = _opt(book_id)
        if not book_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> List[Book]:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def count_books(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]
        except (DatabaseError, IndexError):
            return 0

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> List[Book]:
        """Multi-condition search. Title is a fuzzy match; other fields are exact."""
        conditions, params = [], []
        title = _opt(title)
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title)}%")
        for column, value in (("Auth", author), ("Category", category), ("BookId", book_id), ("Publisher", publisher)):
            value = _opt(value)
            if value:
                conditions.append(f"{column} = ?")
                params.append(value)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def update_book(self, book_id, **fields):
        book_id = _opt(book_id) or ""
        unknown = set(fields) - set(UPDATABLE_COLUMNS)
        if unknown:
            return False, f"Unsupported fields: {', '.join(sorted(unknown))}."
        cleaned = {}
        for key, value in fields.items():
            if value is None:
                continue
            value = _opt(value)
            if key == "book_name":
                ok, err = validator.validate_book_name(value)
            elif key == "auth":
                ok, err = validator.validate_author(value)
            elif key == "category":
                ok, err = validator.validate_category(value)
            elif key == "publisher":
                ok, err = validator.validate_publisher(value)
            elif key == "publish_time":
                ok, err = (True, "") if value is None else validator.validate_date(value)
            else:
                ok, err = validator.validate_stock(value)
            if not ok:
                return False, err
            cleaned[key] = value
        if not cleaned:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                sets, params = [], []
                for key, value in cleaned.items():
                    if key == "num_storage":
                        new_stock = int(value)
                        on_loan = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,))
                        booked = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (book_id,))
                        if new_stock < on_loan:
                            return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                        if new_stock < booked:
                            return False, f"Stock cannot be lower than the {booked} active reservations."
                    sets.append(f"{UPDATABLE_COLUMNS[key]} = ?")
                    params.append(int(value) if key == "num_storage" else value)
                sets.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", params + [book_id])
                sync_inventory(conn, book_id)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", _actor(), f"updated book {book_id}: {', '.join(cleaned)}")
        return True, f"Book {book_id} updated successfully."

    def delete_book(self, book_id):
        book_id = _opt(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                records = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book_id,))
                if records:
                    return False, "Cannot delete: this book has circulation records."
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", _actor(), f"deleted book {book_id}")
        return True, f"Book {book_id} has been deleted."

    def get_book_status(self, book_id):
        """Return {'book', 'borrowers', 'reservations'} or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            borrowers = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book.book_id,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.BookingState AS QueueNo FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book.book_id,),
            )
        except DatabaseError:
            return None
        return {"book": book, "borrowers": borrowers, "reservations": reservations}


book_service = BookService()
