"""Circulation services: borrowing, returning, reservations and record queries."""
import datetime
import sqlite3

from config.settings import LOAN_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR, MAX_SAME_BOOK_BORROW
from services.auth_service import auth_service, current_actor
from utils.database import BusinessRuleError, GENERIC_DB_ERROR, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def today_str():
    return datetime.date.today().isoformat()


def due_date_of(borrow_time):
    """Return the due date (YYYY-MM-DD) for a borrow date string, or None."""
    try:
        start = datetime.date.fromisoformat(str(borrow_time))
    except ValueError:
        return None
    return (start + datetime.timedelta(days=LOAN_DAYS)).isoformat()


def is_overdue(borrow_time):
    due = due_date_of(borrow_time)
    return bool(due) and today_str() > due


class BorrowService:
    """Borrow, return and reservation operations with transactional integrity."""

    def _clean_ids(self, student_id, book_id):
        sid = "" if student_id is None else str(student_id)
        bid = "" if book_id is None else str(book_id).strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, ""

    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Requires a logged-in session. Returns (bool success, str message)."""
        if auth_service.current_user is None:
            log_operation("BORROW_BLOCKED", "anonymous", f"book={book_id} reason=not logged in")
            return False, "Authentication required: please log in before borrowing books."
        sid, bid, err = self._clean_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                user = conn.execute(
                    "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)
                ).fetchone()
                if user is None:
                    raise BusinessRuleError("Student ID not found. Please register first.")
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise BusinessRuleError(f"Book ID {bid} was not found.")
                title = book["BookName"]
                same = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1", (sid, bid)
                ).fetchone()["c"]
                if same >= MAX_SAME_BOOK_BORROW:
                    raise BusinessRuleError(
                        "Duplicate borrowing blocked: this book is already borrowed by the "
                        f"current user ({same} copy/copies held). A user may borrow at most "
                        f"{MAX_SAME_BOOK_BORROW} copies of the same book.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: '{title}' has no available copies. "
                        "You may reserve it instead.")
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                total = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ).fetchone()["c"]
                if total >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {limit} books. "
                        "Return a book first.")
                borrow_date = today_str()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, borrow_date),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            log_operation("BORROW_BLOCKED", sid, f"book={bid} reason={exc}")
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BORROW", str(exc))
            return False, GENERIC_DB_ERROR
        log_operation("BORROW", sid, f"book={bid} title={title}")
        return True, (f"Borrow successful: '{title}' (ID {bid}). "
                      f"Borrowed on {borrow_date}, due {due_date_of(borrow_date)}.")

    def _promote_next_reservation(self, conn, book_id):
        """Notify the first reservation in the queue when a copy becomes available."""
        pending = conn.execute(
            "SELECT RecordId, StudentId, BookingState FROM user_book WHERE BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState, RecordId LIMIT 1",
            (book_id,),
        ).fetchone()
        if pending is None:
            return ""
        available = conn.execute(
            "SELECT NumCanBorrow FROM book WHERE BookId = ?", (book_id,)
        ).fetchone()["NumCanBorrow"]
        if available <= 0:
            return ""
        position = pending["BookingState"]
        conn.execute("DELETE FROM user_book WHERE RecordId = ?", (pending["RecordId"],))
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
            (book_id, position),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (book_id,)
        )
        log_operation("RESERVATION_NOTICE", pending["StudentId"],
                      f"book={book_id} queue position {position} notified")
        return (f"Reservation notice: student {pending['StudentId']} (queue position {position}) "
                "has been notified that a copy is available.")

    def return_book(self, student_id, book_id):
        """Return one borrowed copy. Returns (bool success, str message)."""
        sid, bid, err = self._clean_ids(student_id, book_id)
        if err:
            return False, err
        notice = ""
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY RecordId LIMIT 1", (sid, bid)
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today_str(), loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                notice = self._promote_next_reservation(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("RETURN", str(exc))
            return False, GENERIC_DB_ERROR
        log_operation("RETURN", sid, f"book={bid}")
        message = "Return successful. Stock has been updated."
        if notice:
            message += " " + notice
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        sid, bid, err = self._clean_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    raise BusinessRuleError("Student ID not found. Please register first.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise BusinessRuleError(f"Book ID {bid} was not found.")
                if book["NumStorage"] <= 0:
                    raise BusinessRuleError("This book has no stock, so reservations are not accepted.")
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError("Copies are currently available. Please borrow the book directly.")
                existing = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0", (sid, bid)
                ).fetchone()["c"]
                if existing:
                    raise BusinessRuleError("You are already in the reservation queue for this book.")
                pending = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0", (bid,)
                ).fetchone()["c"]
                if pending >= book["NumStorage"]:
                    raise BusinessRuleError(
                        "The reservation queue is full (maximum equals the stock quantity).")
                position = pending + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today_str(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("RESERVE", str(exc))
            return False, GENERIC_DB_ERROR
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Remove a student's reservation and renumber the queue. Returns (bool, str)."""
        sid, bid, err = self._clean_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0", (sid, bid)
                ).fetchone()
                if row is None:
                    raise BusinessRuleError("No reservation was found for this student and book.")
                position = row["BookingState"]
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > ?", (bid, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (bid,)
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("CANCEL_RESERVATION", str(exc))
            return False, GENERIC_DB_ERROR
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, "Reservation cancelled."

    # ----- queries -----
    def get_user_records(self, student_id):
        """Return {'borrowing': [...], 'history': [...], 'reservations': [...]}."""
        sid = "" if student_id is None else str(student_id).strip()
        base = ("SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? ")
        borrowing = db_manager.execute_query(base + "AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (sid,))
        for row in borrowing:
            row["DueDate"] = due_date_of(row["BorrowTime"]) or "-"
            row["Overdue"] = "Yes" if is_overdue(row["BorrowTime"]) else "No"
        history = db_manager.execute_query(
            base + "AND ub.BorrowState = 0 AND ub.BookingState = 0 "
                   "ORDER BY ub.ReturnTime DESC, ub.RecordId DESC", (sid,))
        reservations = db_manager.execute_query(
            base + "AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState", (sid,))
        return {"borrowing": borrowing, "history": history, "reservations": reservations}

    def get_active_loans(self):
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
        )

    def get_reservation_queue(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        return db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name, ub.BorrowTime AS ReservedOn "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState", (bid,)
        )

    def get_book_circulation(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.ReturnTime, "
            "CASE WHEN ub.BorrowState = 1 THEN 'Borrowed' "
            "WHEN ub.BookingState > 0 THEN 'Reserved (queue ' || ub.BookingState || ')' "
            "ELSE 'Returned' END AS Status "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? ORDER BY ub.RecordId", (bid,)
        )


borrow_service = BorrowService()
