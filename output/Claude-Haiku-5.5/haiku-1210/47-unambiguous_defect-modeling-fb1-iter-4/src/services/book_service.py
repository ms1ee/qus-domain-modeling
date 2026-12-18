"""Book information management."""
import sqlite3

from services.auth_service import auth_service
from utils.database import db_manager, fetch_one_in
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    return "" if value is None else str(value).strip()


def _clean_optional(value):
    text = _clean(value)
    return text if text else None


def _first_error(*results):
    for ok, err in results:
        if not ok:
            return err
    return None


def _check(result):
    ok, err = result
    return None if ok else err


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean_optional(category)
        pub = _clean_optional(publisher)
        ptime = _clean_optional(publish_time)
        results = [
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat or ""),
            validator.validate_publisher(pub or ""),
            validator.validate_non_negative_int(num_storage),
        ]
        if ptime:
            results.append(validator.validate_date(ptime))
        err = _first_error(*results)
        if err:
            return False, err
        stock = int(_clean(num_storage))
        try:
            with db_manager.transaction() as conn:
                if fetch_one_in(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is not None:
                    return False, f"Book ID '{bid}' already exists. Use the update function to modify it."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, ptime, stock, stock),
                )
        except (sqlite3.Error, OSError) as exc:
            log_error("BOOK_ADD", f"{bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_ADD", auth_service.operator_id(), f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return int(rows[0]["c"]) if rows else 0

    def search_by_title(self, keyword):
        kw = _clean(keyword)
        if not kw:
            return []
        return db_manager.execute_query(
            "SELECT * FROM book WHERE instr(lower(BookName), lower(?)) > 0 ORDER BY BookName", (kw,)
        )

    def search_by_author(self, author):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (_clean(author),)
        )

    def search_by_category(self, category):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Category = ? ORDER BY BookName", (_clean(category),)
        )

    def search_by_publisher(self, publisher):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (_clean(publisher),)
        )

    def search_by_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def get_book_detail(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        circulation = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? ORDER BY ub.BorrowTime DESC",
            (book["BookId"],),
        )
        return {"book": book, "circulation": circulation}

    def update_book(self, book_id, **fields):
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        changes = {}
        new_total = None
        for key, value in fields.items():
            if value is None:
                continue
            if key == "book_name":
                err = _check(validator.validate_book_title(value))
                changes["BookName"] = _clean(value)
            elif key == "auth":
                err = _check(validator.validate_author(value))
                changes["Auth"] = _clean(value)
            elif key == "category":
                err = _check(validator.validate_category(value))
                changes["Category"] = _clean_optional(value)
            elif key == "publisher":
                err = _check(validator.validate_publisher(value))
                changes["Publisher"] = _clean_optional(value)
            elif key == "publish_time":
                err = _check(validator.validate_date(value))
                changes["PublishTime"] = _clean(value)
            elif key == "num_storage":
                err = _check(validator.validate_non_negative_int(value))
                if err is None:
                    new_total = int(_clean(value))
            else:
                return False, f"Unknown field '{key}'."
            if err:
                return False, err
        if not changes and new_total is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                book = fetch_one_in(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found."
                if new_total is not None:
                    on_loan = fetch_one_in(
                        conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                    )["c"]
                    if new_total < on_loan:
                        return False, f"Total copies cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if new_total < book["NumBookinged"]:
                        return False, (f"Total copies cannot be lower than the {book['NumBookinged']} "
                                       "active reservation(s).")
                    shelf = new_total - on_loan
                    changes["NumStorage"] = shelf
                    changes["NumCanBorrow"] = shelf
                assignments = ", ".join(f"{column} = ?" for column in changes)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*changes.values(), bid),
                )
        except (sqlite3.Error, OSError) as exc:
            log_error("BOOK_UPDATE", f"{bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_UPDATE", auth_service.operator_id(), f"book_id={bid} fields={list(changes)}")
        return True, f"Book {bid} information updated successfully."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                book = fetch_one_in(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found."
                on_loan = fetch_one_in(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )["c"]
                if on_loan:
                    return False, f"Cannot delete: {on_loan} copy(ies) are currently on loan."
                queued = fetch_one_in(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                )["c"]
                if queued:
                    return False, f"Cannot delete: {queued} active reservation(s) exist."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except (sqlite3.Error, OSError) as exc:
            log_error("BOOK_DELETE", f"{bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_DELETE", auth_service.operator_id(), f"book_id={bid}")
        return True, f"Book '{book['BookName']}' (ID: {bid}) has been deleted."


book_service = BookService()
