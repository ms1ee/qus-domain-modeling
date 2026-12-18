"""Circulation service: borrowing, returning, reserving and circulation queries."""

import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean_id(value):
    return "" if value is None else str(value).strip()


def _parse_date(text):
    try:
        return date.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def _overdue_days(borrow_time, today):
    """Number of days beyond the loan period (0 if not overdue)."""
    borrowed = _parse_date(borrow_time)
    if borrowed is None:
        return 0
    return max(0, (today - borrowed).days - LOAN_PERIOD_DAYS)


def _scalar(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return row[0] if row is not None and row[0] is not None else 0


class BorrowService:
    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        current = auth_service.current_user
        if current is None:
            return False, "You must log in before borrowing books."
        sid = _clean_id(student_id)
        bid = _clean_id(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = date.today()
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("Student ID not found.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessRuleError("Book ID not found.")
                active = _scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )
                if active >= MAX_BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: the maximum of {MAX_BORROW_LIMIT} books per reader "
                        "has been reached and cannot be exceeded. Return a book first."
                    )
                same_loan = _scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if same_loan > 0:
                    raise BusinessRuleError("You already have this book on loan.")
                stock = int(book["NumStorage"] or 0)
                available = int(book["NumCanBorrow"] or 0)
                if stock <= 0 or available <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: '{book['BookName']}' has no copies available. "
                        "You can reserve it to join the queue."
                    )
                reservation = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if reservation is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today.isoformat(), reservation["RecordId"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?",
                        (bid,),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today.isoformat()),
                    )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, "
                    "NumCanBorrow = MAX(NumCanBorrow - 1, 0), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                remaining = stock - 1
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("borrow", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("borrow", sid, f"book={bid}")
        return True, (
            f"Borrow successful: '{title}' (ID {bid}). Due date: {due.isoformat()}. "
            f"Remaining available copies: {remaining}."
        )

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid = _clean_id(student_id)
        bid = _clean_id(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for this student.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today.isoformat(), loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_row = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                ).fetchone()
                book_row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                borrow_time = loan["BorrowTime"]
                next_student = next_row["StudentId"] if next_row is not None else None
                title = book_row["BookName"] if book_row is not None else bid
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("return", str(exc))
            return False, DB_ERROR_MESSAGE
        late_days = _overdue_days(borrow_time, today)
        message = f"Return successful: '{title}' (ID {bid}) has been returned."
        if late_days > 0:
            message += f" Note: returned {late_days} day(s) overdue."
        if next_student is not None:
            message += f" Next in the reservation queue: student {next_student} has been notified."
            log_system_event("reservation notification", f"book={bid} student={next_student}")
        log_operation("return", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book.

        Returns (bool success, str message) and the message contains the queue number.
        """
        sid = _clean_id(student_id)
        bid = _clean_id(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("Student ID not found.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessRuleError("Book ID not found.")
                title = book["BookName"]
                if int(book["NumStorage"] or 0) > 0 and int(book["NumCanBorrow"] or 0) > 0:
                    raise BusinessRuleError(
                        f"'{title}' is currently available. Please borrow it directly instead of reserving."
                    )
                if _scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ) > 0:
                    raise BusinessRuleError("You already have this book on loan.")
                if _scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ) > 0:
                    raise BusinessRuleError("You already have a reservation for this book.")
                loans_total = _scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )
                total_copies = int(book["NumStorage"] or 0) + loans_total
                if total_copies <= 0:
                    raise BusinessRuleError("No copies of this book exist, so no reservation can be made.")
                if int(book["NumBookinged"] or 0) >= total_copies:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                position = _scalar(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                )
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("reserve", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("reserve", sid, f"book={bid} queue={position}")
        return True, (
            f"Reservation successful for '{title}'. Your queue number is {position}. "
            "You will be notified when a copy is returned."
        )

    def cancel_reservation(self, student_id, book_id):
        """Cancel a pending reservation. Returns (bool success, str message)."""
        sid = _clean_id(student_id)
        bid = _clean_id(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0 LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if row is None:
                    raise BusinessRuleError("You have no pending reservation for this book.")
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
                conn.execute(
                    "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("cancel reservation", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("cancel reservation", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    def get_user_circulation(self, student_id):
        """Return {'borrowing': [...], 'reservations': [...], 'history': [...]} for a user."""
        sid = _clean_id(student_id)
        rows = db_manager.execute_query(
            "SELECT r.RecordId, r.StudentId, r.BookId, r.BorrowTime, r.ReturnTime, r.BorrowState, "
            "r.BookingState, b.BookName FROM user_book r JOIN book b ON r.BookId = b.BookId "
            "WHERE r.StudentId = ? ORDER BY r.BorrowTime DESC, r.RecordId DESC",
            (sid,),
        )
        today = date.today()
        result = {"borrowing": [], "reservations": [], "history": []}
        for row in rows:
            if row["BorrowState"] == 1:
                row["overdue_days"] = _overdue_days(row["BorrowTime"], today)
                result["borrowing"].append(row)
            elif row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["ReturnTime"] is not None:
                result["history"].append(row)
        return result

    def get_active_loans(self):
        """All currently borrowed copies with overdue information."""
        rows = db_manager.execute_query(
            "SELECT r.RecordId, r.StudentId, r.BookId, r.BorrowTime, u.Name, b.BookName "
            "FROM user_book r JOIN book b ON r.BookId = b.BookId JOIN user u ON u.StudentId = r.StudentId "
            "WHERE r.BorrowState = 1 ORDER BY r.BorrowTime, r.RecordId"
        )
        today = date.today()
        for row in rows:
            row["overdue_days"] = _overdue_days(row["BorrowTime"], today)
        return rows

    def get_pending_reservations(self):
        """All pending reservations ordered by book and queue position."""
        return db_manager.execute_query(
            "SELECT r.RecordId, r.StudentId, r.BookId, r.BookingState, r.BorrowTime, u.Name, b.BookName "
            "FROM user_book r JOIN book b ON r.BookId = b.BookId JOIN user u ON u.StudentId = r.StudentId "
            "WHERE r.BorrowState = 0 AND r.BookingState > 0 ORDER BY r.BookId, r.BookingState"
        )

    def count_active_loans(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1")
        return int(rows[0]["total"]) if rows else 0

    def count_pending_reservations(self):
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
        )
        return int(rows[0]["total"]) if rows else 0


borrow_service = BorrowService()
