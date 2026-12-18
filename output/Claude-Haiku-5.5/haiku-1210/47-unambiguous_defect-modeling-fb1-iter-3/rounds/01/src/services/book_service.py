"""Book catalogue management and inventory maintenance.

Inventory model:
- NumStorage: total copies owned.
- NumCanBorrow: copies currently available for loan (stock).
- NumBookinged: number of users waiting in the reservation queue.
"""
import sqlite3

from models.book import Book
from models.loan_record import LoanRecord
from services.auth_service import auth_service
from utils.database import DB_ERROR_MESSAGE, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

SEARCH_FIELDS = {
    "title": "BookName",
    "author": "Auth",
    "category": "Category",
    "book_id": "BookId",
    "publisher": "Publisher",
}
UPDATABLE_FIELDS = ("book_name", "auth", "category", "publisher", "publish_time", "num_storage")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category)
        pub = clean_text(publisher)
        pdate = clean_text(publish_time)
        stock_text = clean_text(num_storage)
        checks = [
            validator.validate_book_id(bid),
            validator.validate_text(name, "Book title", 30),
            validator.validate_text(author, "Author", 20),
            validator.validate_text(cat, "Category", 10, required=False),
            validator.validate_text(pub, "Publisher", 30, required=False),
            validator.validate_date(pdate) if pdate else (True, ""),
            validator.validate_stock(stock_text),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use the update function to change it or add stock."
        stock = int(stock_text)
        saved = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat or None, pub or None, pdate or None, stock, stock),
        )
        if not saved:
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_ADD", auth_service.actor_id(), f"id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' ({bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, **changes):
        bid = clean_text(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, f"Book '{bid}' was not found."
        if not changes:
            return False, "No changes were provided."
        unknown = sorted(set(changes) - set(UPDATABLE_FIELDS))
        if unknown:
            return False, f"Unsupported field(s): {', '.join(unknown)}."

        values = {}
        for key, raw in changes.items():
            value = clean_text(raw)
            if key == "book_name":
                ok, msg = validator.validate_text(value, "Book title", 30)
                if not ok:
                    return False, msg
                values["BookName"] = value
            elif key == "auth":
                ok, msg = validator.validate_text(value, "Author", 20)
                if not ok:
                    return False, msg
                values["Auth"] = value
            elif key == "category":
                ok, msg = validator.validate_text(value, "Category", 10, required=False)
                if not ok:
                    return False, msg
                values["Category"] = value or None
            elif key == "publisher":
                ok, msg = validator.validate_text(value, "Publisher", 30, required=False)
                if not ok:
                    return False, msg
                values["Publisher"] = value or None
            elif key == "publish_time":
                if value:
                    ok, msg = validator.validate_date(value)
                    if not ok:
                        return False, msg
                values["PublishTime"] = value or None
            elif key == "num_storage":
                ok, msg = validator.validate_stock(value)
                if not ok:
                    return False, msg
                new_storage = int(value)
                borrowed = book.num_storage - book.num_can_borrow
                if new_storage < borrowed:
                    return False, f"Stock cannot be lower than the {borrowed} copy(ies) currently on loan."
                if new_storage < book.num_booked:
                    return False, f"Stock cannot be lower than the {book.num_booked} pending reservation(s)."
                values["NumStorage"] = new_storage
                values["NumCanBorrow"] = new_storage - borrowed

        assignments = ", ".join(f"{column} = ?" for column in values)
        params = list(values.values()) + [bid]
        saved = db_manager.execute_update(
            f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            params,
        )
        if not saved:
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_UPDATE", auth_service.actor_id(), f"id={bid} fields={sorted(changes)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        bid = clean_text(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, f"Book '{bid}' was not found."
        if book.num_can_borrow < book.num_storage:
            return False, "Cannot delete: some copies are currently on loan."
        if book.num_booked > 0:
            return False, "Cannot delete: the book has pending reservations."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                ).fetchone()["c"]
                if active:
                    return False, "Cannot delete: active loans or reservations exist."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("BOOK_DELETE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_DELETE", auth_service.actor_id(), f"id={bid} title={book.book_name}")
        return True, f"Book '{book.book_name}' ({bid}) has been deleted."

    def search_books(self, field, keyword):
        """Single-condition search. field: title, author, category, book_id or publisher."""
        return self.advanced_search({field: keyword})

    def advanced_search(self, filters):
        """Multi-condition search (AND). Title is a fuzzy match; other fields are exact."""
        if not filters:
            return []
        clauses, params = [], []
        for field, keyword in filters.items():
            column = SEARCH_FIELDS.get(field)
            kw = clean_text(keyword)
            if column is None or not kw or len(kw) > 30:
                return []
            if field == "title":
                escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                clauses.append(f"{column} LIKE ? ESCAPE '\\'")
                params.append(f"%{escaped}%")
            else:
                clauses.append(f"{column} = ?")
                params.append(kw)
        sql = "SELECT * FROM book WHERE " + " AND ".join(clauses) + " ORDER BY BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def get_book_status(self, book_id):
        """Return book details with current borrowers, reservation queue and totals."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        borrowers = [
            LoanRecord.from_row(row)
            for row in db_manager.execute_query(
                "SELECT * FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
                (book.book_id,),
            )
        ]
        queue = [
            LoanRecord.from_row(row)
            for row in db_manager.execute_query(
                "SELECT * FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
                (book.book_id,),
            )
        ]
        count_rows = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book.book_id,)
        )
        total = int(count_rows[0]["c"]) if count_rows else 0
        return {"book": book, "borrowers": borrowers, "queue": queue, "total_circulations": total}


book_service = BookService()
