"""Circulation service: borrowing, returning, reserving and circulation queries.

Inventory model:
  * NumStorage: stock quantity. Borrowing decreases it by 1; returning increases it by 1.
  * NumCanBorrow: available quantity. Kept equal to NumStorage for copies in the library.
  * Total copies owned = NumStorage + copies currently on loan (used for the reservation limit).
"""

import sqlite3
from datetime import date, datetime, timedelta

from config.settings import (
    BORROW_LIMIT_ADMIN,
    BORROW_LIMIT_USER,
    LOAN_PERIOD_DAYS,
    MAX_COPIES_PER_USER_PER_BOOK,
)
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import clean_text, validator


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _borrow_date(borrow_time):
    try:
        return datetime.strptime(str(borrow_time)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def due_date_text(borrow_time):
    """Return the due date (YYYY-MM-DD) for a loan started at borrow_time."""
    borrowed = _borrow_date(borrow_time)
    if borrowed is None:
        return "-"
    return (borrowed + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time, today=None):
    """A loan is overdue once the loan period has expired."""
    borrowed = _borrow_date(borrow_time)
    if borrowed is None:
        return False
    today = today or date.today()
    return (today - borrowed) > timedelta(days=LOAN_PERIOD_DAYS)


def _decorate_loans(rows):
    for row in rows:
        row["Overdue"] = is_overdue(row["BorrowTime"])
        row["DueDate"] = due_date_text(row["BorrowTime"])
        row["Status"] = "OVERDUE" if row["Overdue"] else "On loan"
    return rows


def cancel_waiting_reservation(cursor, loan_id, book_id, position):
    """Remove a waiting reservation and move later queue entries forward by one.

    Must be called inside a transaction.
    """
    cursor.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
        (loan_id,))
    cursor.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, position))
    cursor.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,))


class BorrowService:
    """Borrowing, returning and reservation business rules."""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as cur:
                users = db_manager.fetch(cur, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, f"Student ID {sid} is not registered."
                books = db_manager.fetch(
                    cur, "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,))
                if not books:
                    return False, f"Book ID {bid} does not exist."
                book = books[0]
                title = book["BookName"]
                available = int(book["NumCanBorrow"] or 0)
                if available <= 0:
                    return False, (f"Insufficient stock: '{title}' has no available copies. "
                                   "You may reserve it instead.")

                is_admin = int(users[0]["IsAdmin"] or 0) == 1
                limit = BORROW_LIMIT_ADMIN if is_admin else BORROW_LIMIT_USER
                active = db_manager.fetch(
                    cur, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))[0]["c"]
                if active >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books at a time."

                same = db_manager.fetch(
                    cur, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid))[0]["c"]
                if same >= MAX_COPIES_PER_USER_PER_BOOK:
                    return False, (f"You have already borrowed '{title}' "
                                   f"({MAX_COPIES_PER_USER_PER_BOOK} copies, the maximum).")

                waiting = db_manager.fetch(
                    cur, "SELECT LoanId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                         "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState LIMIT 1", (sid, bid))
                if waiting:
                    position = int(waiting[0]["BookingState"])
                else:
                    position = int(book["NumBookinged"] or 0) + 1
                # Reservations ahead of this borrower take the available copies first.
                if position - 1 >= available:
                    return False, "All available copies are reserved for users ahead in the queue."

                cur.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)", (sid, bid, _now()))
                cur.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                if waiting:
                    cancel_waiting_reservation(cur, waiting[0]["LoanId"], bid, position)

            log_operation("BORROW", sid, f"borrowed book {bid} ('{title}')")
            return True, (f"Borrow successful: '{title}' (ID {bid}) borrowed by {sid}. "
                          f"Please return it by {due_date_text(_now())}.")
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, "A database error occurred. Please try again."

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as cur:
                loans = db_manager.fetch(
                    cur, "SELECT LoanId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                         "ORDER BY LoanId LIMIT 1", (sid, bid))
                if not loans:
                    return False, "No active loan of this book was found for this student ID."
                cur.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE LoanId = ?", (_now(), loans[0]["LoanId"]))
                cur.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                book = db_manager.fetch(cur, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = book[0]["BookName"] if book else bid
                next_waiting = db_manager.fetch(
                    cur, "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                         "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))

            message = f"Return successful: '{title}' has been returned."
            if next_waiting:
                notified = next_waiting[0]["StudentId"]
                position = next_waiting[0]["BookingState"]
                message += (f" Reservation notice: student {notified} (queue position {position}) "
                            "has been notified that the book is available.")
                log_system_event("RESERVATION_NOTICE", f"book={bid} student={notified} position={position}")
            log_operation("RETURN", sid, f"returned book {bid} ('{title}')")
            return True, message
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, "A database error occurred. Please try again."

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as cur:
                if not db_manager.fetch(cur, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID {sid} is not registered."
                books = db_manager.fetch(
                    cur, "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book ID {bid} does not exist."
                book = books[0]
                title = book["BookName"]
                existing = db_manager.fetch(
                    cur, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                         "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
                if existing:
                    return False, (f"You are already in the reservation queue for '{title}' "
                                   f"(queue number {existing[0]['BookingState']}).")
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, f"'{title}' has available copies. Please borrow it instead of reserving."
                on_loan = db_manager.fetch(
                    cur, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))[0]["c"]
                total_copies = int(book["NumStorage"] or 0) + int(on_loan)
                if int(book["NumBookinged"] or 0) >= total_copies:
                    return False, f"The reservation queue for '{title}' is full."
                position = int(book["NumBookinged"] or 0) + 1
                cur.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)", (sid, bid, _now(), position))
                cur.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
            log_operation("RESERVE", sid, f"reserved book {bid}, queue number {position}")
            return True, f"Reservation successful for '{title}'. Your queue number is {position}."
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, "A database error occurred. Please try again."

    def get_user_circulation(self, student_id):
        """Return {'current', 'reservations', 'history'} for a user, or None if not found."""
        sid = clean_text(student_id)
        if not sid:
            return None
        if not db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
            return None
        base = ("SELECT ub.LoanId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON ub.BookId = b.BookId "
                "WHERE ub.StudentId = ? ")
        current = db_manager.execute_query(base + "AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (sid,))
        reservations = db_manager.execute_query(
            base + "AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState", (sid,))
        history = db_manager.execute_query(
            base + "AND ub.BorrowState = 0 AND ub.BookingState = 0 AND ub.ReturnTime IS NOT NULL "
                   "ORDER BY ub.ReturnTime DESC", (sid,))
        return {
            "current": _decorate_loans(current),
            "reservations": reservations,
            "history": history,
        }

    def list_active_loans(self):
        """Return all currently borrowed items with overdue flags."""
        rows = db_manager.execute_query(
            "SELECT ub.LoanId, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON ub.StudentId = u.StudentId "
            "JOIN book b ON ub.BookId = b.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return _decorate_loans(rows)


borrow_service = BorrowService()
