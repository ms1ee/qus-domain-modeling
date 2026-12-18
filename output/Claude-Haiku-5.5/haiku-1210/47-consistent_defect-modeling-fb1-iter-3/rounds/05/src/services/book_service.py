"""Book catalogue and inventory management.

Inventory model:
  NumStorage   - total copies owned by the library
  NumCanBorrow - copies currently on the shelf (available for loan)
  NumBookinged - number of users waiting in the reservation queue
"""
import sqlite3

from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

# key used by callers -> (validator, optional?, column name)
FIELD_CHECKS = {
    "book_name": (validator.validate_book_name, False, "BookName"),
    "auth": (validator.validate_author, False, "Auth"),
    "category": (validator.validate_category, True, "Category"),
    "publisher": (validator.validate_publisher, True, "Publisher"),
    "publish_time": (validator.validate_date, True, "PublishTime"),
    "num_storage": (validator.validate_non_negative_int, False, "NumStorage"),
}


def _check_field(value, check, optional=False):
    """Returns (valid, cleaned value or None, error message)."""
    if optional and (value is None or str(value).strip() == ""):
        return True, None, ""
    ok, msg = check(value)
    return ok, (str(value).strip() if ok else None), msg


class BookService:
    """Business operations on the book table."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        ok, title, msg = _check_field(book_name, validator.validate_book_name)
        if not ok:
            return False, msg
        ok, bid, msg = _check_field(book_id, validator.validate_book_id)
        if not ok:
            return False, msg
        ok, author, msg = _check_field(auth, validator.validate_author)
        if not ok:
            return False, msg
        ok, cat, msg = _check_field(category, validator.validate_category, optional=True)
        if not ok:
            return False, msg
        ok, pub, msg = _check_field(publisher, validator.validate_publisher, optional=True)
        if not ok:
            return False, msg
        ok, pub_date, msg = _check_field(publish_time, validator.validate_date, optional=True)
        if not ok:
            return False, msg
        ok, copies, msg = validator.parse_non_negative_int(0 if num_storage is None else num_storage)
        if not ok:
            return False, msg
        if self.get_book_by_id(bid) is not None:
            return False, f"A book with ID {bid} already exists."
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (title, bid, author, cat, pub, pub_date, copies, copies),
                )
        except sqlite3.IntegrityError:
            return False, f"A book with ID {bid} already exists."
        except sqlite3.Error as exc:
            log_error("BOOK_ADD", str(exc))
            return False, "Adding the book failed because of a database error."
        log_operation("BOOK_ADD", "admin", f"added book {bid} '{title}' with {copies} copies")
        return True, f"Book '{title}' (ID {bid}) added with {copies} copies."

    def get_book_by_id(self, book_id):
        if book_id is None or str(book_id).strip() == "":
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other criteria are exact matches."""
        clauses, params = [], []
        if title:
            escaped = str(title).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        if author:
            clauses.append("Auth = ?")
            params.append(str(author).strip())
        if category:
            clauses.append("Category = ?")
            params.append(str(category).strip())
        if book_id:
            clauses.append("BookId = ?")
            params.append(str(book_id).strip())
        if publisher:
            clauses.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookId"
        return db_manager.execute_query(sql, params)

    def get_book_status(self, book_id):
        """Detailed book information with its circulation status."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        rows = db_manager.execute_query(
            "SELECT ub.RecordId, ub.StudentId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, u.Name AS UserName FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? ORDER BY ub.BorrowTime, ub.RecordId",
            (book["BookId"],),
        )
        loans = [r for r in rows if r["BorrowState"] == 1]
        reservations = sorted((r for r in rows if r["BookingState"] > 0), key=lambda r: r["BookingState"])
        history = [r for r in rows if r["BorrowState"] == 0 and r["BookingState"] == 0]
        return {"book": book, "loans": loans, "reservations": reservations, "history_count": len(history)}

    def update_book(self, book_id, **fields):
        """Update book fields. Keyword names: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = str(book_id or "").strip()
        if not bid:
            return False, "Book ID is required."
        if not fields:
            return False, "No changes were provided."
        unknown = [key for key in fields if key not in FIELD_CHECKS]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}"
        changes = {}
        for key, value in fields.items():
            check, optional, column = FIELD_CHECKS[key]
            ok, clean, msg = _check_field(value, check, optional)
            if not ok:
                return False, msg
            changes[column] = int(clean) if column == "NumStorage" else clean
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                current = dict(row)
                if "NumStorage" in changes:
                    new_total = changes.pop("NumStorage")
                    on_loan = current["NumStorage"] - current["NumCanBorrow"]
                    if new_total < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if new_total < current["NumBookinged"]:
                        return False, "Stock cannot be lower than the current reservation count."
                    changes["NumStorage"] = new_total
                    changes["NumCanBorrow"] = new_total - on_loan
                assignments = [f"{column} = ?" for column in changes]
                params = list(changes.values())
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params + [bid])
        except sqlite3.Error as exc:
            log_error("BOOK_UPDATE", str(exc))
            return False, "Update failed because of a database error."
        log_operation("BOOK_UPDATE", "admin", f"book {bid} modified: {', '.join(changes)}")
        return True, "Modification successful. Book information has been updated."

    def delete_book(self, book_id):
        bid = str(book_id or "").strip()
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                records = conn.execute("SELECT COUNT(*) FROM user_book WHERE BookId = ?", (bid,)).fetchone()[0]
                if records:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("BOOK_DELETE", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("BOOK_DELETE", "admin", f"deleted book {bid}")
        return True, f"Book {bid} has been deleted."


book_service = BookService()
