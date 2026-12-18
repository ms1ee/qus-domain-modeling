"""Circulation service: borrowing, returning, reserving and cancelling reservations.

Business rules:
- The requester must be logged in. Regular users may only act on their own account;
  administrators may act on behalf of other users.
- Active loans are capped at MAX_BORROW_USER (regular) or MAX_BORROW_ADMIN (administrator).
- A book can be borrowed only while stock (NumCanBorrow) > 0, and only once per user at a time.
- Borrowing decreases the stock quantity (NumStorage and NumCanBorrow) by 1; returning increases it by 1.
- Reservations are a FIFO queue (BookingState holds the queue position). They are only
  accepted while the book is out of stock and the queue is capped at the total stock.
- A return increases stock and notifies the first user in the reservation queue.
- Every state change runs inside one IMMEDIATE transaction.
"""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from models.book import Book
from models.loan_record import LoanRecord
from models.user import User
from services.auth_service import auth_service
from utils.database import DB_ERROR_MESSAGE, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

_LOAN_SELECT = (
    "SELECT ub.*, b.BookName AS BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId"
)


def _today_str():
    return date.today().isoformat()


def _load_user(conn, sid):
    row = conn.execute("SELECT * FROM user WHERE StudentId = ?", (sid,)).fetchone()
    return User.from_row(dict(row)) if row else None


def _load_book(conn, bid):
    row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
    return Book.from_row(dict(row)) if row else None


def _load_record(conn, sid, bid):
    row = conn.execute(
        "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
    ).fetchone()
    return LoanRecord.from_row(dict(row)) if row else None


def _count_active_loans(conn, sid):
    return int(
        conn.execute(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        ).fetchone()["c"]
    )


def _remove_reservation(conn, sid, bid):
    """Take a user out of the reservation queue and close the gap behind them."""
    row = conn.execute(
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
    ).fetchone()
    if row is None or row["BookingState"] <= 0:
        return False
    position = row["BookingState"]
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
        (sid, bid),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
        (bid, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (bid,),
    )
    return True


def _purge_empty_row(conn, sid, bid):
    """Delete a reservation-only row that no longer represents anything."""
    conn.execute(
        "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? "
        "AND BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NULL",
        (sid, bid),
    )


def _notify_next_reservation(conn, bid):
    """Notify the head of the reservation queue that a copy is available."""
    head = conn.execute(
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState LIMIT 1",
        (bid,),
    ).fetchone()
    if head is None:
        return None
    sid = head["StudentId"]
    _remove_reservation(conn, sid, bid)
    _purge_empty_row(conn, sid, bid)
    log_operation("RESERVATION_NOTICE", sid, f"book={bid} is available; reserved user notified")
    return sid


class BorrowService:
    @staticmethod
    def get_borrow_limit(user):
        return MAX_BORROW_ADMIN if user.is_admin_user else MAX_BORROW_USER

    @staticmethod
    def _check_identity(student_id):
        """Return (student_id, error). Requires login and own-account access
        (administrators are exempt)."""
        if not auth_service.is_logged_in():
            return None, "Please log in first."
        sid = clean_text(student_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, msg
        current = auth_service.current_user
        if sid != current.student_id and not current.is_admin_user:
            return None, "Identity check failed: you can only operate on your own account."
        return sid, ""

    def _precheck(self, student_id, book_id):
        sid, error = self._check_identity(student_id)
        if error:
            return None, None, error
        bid = clean_text(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, ""

    def borrow_book(self, student_id, book_id):
        sid, bid, error = self._precheck(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = _load_user(conn, sid)
                if user is None:
                    return False, "User account not found."
                book = _load_book(conn, bid)
                if book is None:
                    return False, f"Book '{bid}' was not found."
                record = _load_record(conn, sid, bid)
                if record is not None and record.borrow_state:
                    return False, f"You already have '{book.book_name}' on loan (due {record.due_date})."
                active = _count_active_loans(conn, sid)
                limit = self.get_borrow_limit(user)
                if active >= limit:
                    return False, f"Borrowing limit reached ({active}/{limit}). Return a book before borrowing another."
                if book.num_can_borrow <= 0:
                    return False, f"'{book.book_name}' is out of stock. You can reserve it instead."
                if record is not None and record.booking_state > 0:
                    _remove_reservation(conn, sid, bid)
                today = _today_str()
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except sqlite3.Error as exc:
            log_error("BORROW", str(exc))
            return False, DB_ERROR_MESSAGE
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BORROW", sid, f"book={bid} due={due}")
        return True, (
            f"Borrowed '{book.book_name}' successfully. Due date: {due}. "
            f"Remaining stock: {book.num_can_borrow - 1}."
        )

    def return_book(self, student_id, book_id):
        sid, bid, error = self._precheck(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                record = _load_record(conn, sid, bid)
                if record is None or not record.borrow_state:
                    return False, "No active loan of this book was found for this user."
                book = _load_book(conn, bid)
                if book is None:
                    return False, f"Book '{bid}' was not found."
                overdue = record.is_overdue
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (_today_str(), sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                notified = _notify_next_reservation(conn, bid)
                new_stock = book.num_can_borrow + 1
        except sqlite3.Error as exc:
            log_error("RETURN", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("RETURN", sid, f"book={bid} notified={notified or '-'}")
        message = f"'{book.book_name}' returned successfully. Stock now: {new_stock}."
        if overdue:
            message += " Note: this book was returned after its due date."
        if notified:
            message += f" Reserved user {notified} has been notified that the book is available."
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, error = self._precheck(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if _load_user(conn, sid) is None:
                    return False, "User account not found."
                book = _load_book(conn, bid)
                if book is None:
                    return False, f"Book '{bid}' was not found."
                record = _load_record(conn, sid, bid)
                if record is not None and record.borrow_state:
                    return False, "You currently have this book on loan and cannot reserve it."
                if record is not None and record.booking_state > 0:
                    return False, (
                        f"You are already in the reservation queue for '{book.book_name}' "
                        f"at position {record.booking_state}."
                    )
                if book.num_can_borrow > 0:
                    return False, f"'{book.book_name}' is available now. Please borrow it instead of reserving."
                if book.num_booked >= book.num_storage:
                    return False, "The reservation queue is full for this book."
                queue_no = book.num_booked + 1
                today = _today_str()
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, queue_no),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, queue_no, sid, bid),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except sqlite3.Error as exc:
            log_error("RESERVE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVE", sid, f"book={bid} queue={queue_no}")
        return True, (
            f"Reservation successful for '{book.book_name}'. Your queue number is {queue_no}. "
            "You will be notified when a copy is returned."
        )

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = self._precheck(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                record = _load_record(conn, sid, bid)
                if record is None or record.booking_state <= 0:
                    return False, "You have no reservation for this book."
                _remove_reservation(conn, sid, bid)
                _purge_empty_row(conn, sid, bid)
        except sqlite3.Error as exc:
            log_error("CANCEL_RESERVATION", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVE_CANCEL", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a user."""
        empty = {"borrowed": [], "reserved": [], "returned": []}
        sid, error = self._check_identity(student_id)
        if error:
            return empty
        rows = db_manager.execute_query(_LOAN_SELECT + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC", (sid,))
        records = [LoanRecord.from_row(row) for row in rows]
        return {
            "borrowed": [r for r in records if r.borrow_state],
            "reserved": [r for r in records if not r.borrow_state and r.booking_state > 0],
            "returned": [r for r in records if not r.borrow_state and r.booking_state == 0 and r.return_time],
        }

    def get_active_loans(self):
        rows = db_manager.execute_query(_LOAN_SELECT + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [LoanRecord.from_row(row) for row in rows]


borrow_service = BorrowService()
