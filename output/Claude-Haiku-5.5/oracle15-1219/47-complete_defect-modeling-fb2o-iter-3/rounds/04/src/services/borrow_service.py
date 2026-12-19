"""Circulation services: borrowing, returning and reservations (transactional)."""
import sqlite3
from datetime import date

from config.settings import MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.query_service import compute_due_date
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def renumber_queue_tx(conn, book_id):
    """Re-assign queue positions 1..n for the reservations of a book."""
    rows = conn.execute(
        "SELECT rowid AS rid FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY BookingState, rowid",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE rowid = ?", (position, row["rid"]))


def remove_reservation_tx(conn, student_id, book_id):
    """Remove a user's reservation inside an open transaction. Returns True if removed."""
    row = conn.execute(
        "SELECT rowid AS rid FROM user_book WHERE StudentId = ? AND BookId = ? "
        "AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    ).fetchone()
    if row is None:
        return False
    conn.execute("DELETE FROM user_book WHERE rowid = ?", (row["rid"],))
    conn.execute(
        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    renumber_queue_tx(conn, book_id)
    return True


def _today():
    return date.today().isoformat()


class BorrowService:
    @staticmethod
    def _clean_ids(student_id, book_id):
        return str(student_id or "").strip(), str(book_id or "").strip()

    def count_active_loans(self, student_id):
        return db_manager.scalar(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (str(student_id).strip(),),
            default=0,
        )

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        # Authentication check: a user must be logged in and may only borrow for their own account
        # (administrators may act for any student).
        if auth_service.current_user is None:
            return False, "Please log in before borrowing books."
        sid, bid = self._clean_ids(student_id, book_id)
        if not auth_service.is_admin() and auth_service.current_user["StudentId"] != sid:
            return False, "You can only borrow books for your own account."

        valid, msg = validator.validate_student_id(sid)
        if not valid:
            return False, msg
        valid, msg = validator.validate_book_id(bid)
        if not valid:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "Student ID not found. Please register first."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    return False, f"Book ID '{bid}' was not found."

                # Duplicate borrowing check: the same book cannot be held twice at once.
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                ).fetchone():
                    return False, "You already have this book on loan. Return it before borrowing it again."

                # Borrowing limit check (applies to the number of books held at once).
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if active >= MAX_BORROW_LIMIT:
                    return False, (f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books "
                                   "at a time. Please return a book before borrowing another.")

                available = int(book["NumCanBorrow"] or 0)
                on_shelf = int(book["NumStorage"] or 0)
                if available <= 0 or on_shelf <= 0:
                    return False, (f"Insufficient stock for '{book['BookName']}'. "
                                   "Use the reservation feature to join the queue.")

                has_reservation = conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone() is not None
                queued = int(book["NumBookinged"] or 0)
                if not has_reservation and queued >= available:
                    return False, ("All available copies are held for users in the reservation queue. "
                                   "Please reserve this book instead.")

                borrow_date = _today()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, borrow_date),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                remove_reservation_tx(conn, sid, bid)
                title = book["BookName"]
                due = compute_due_date(borrow_date)
            log_operation("borrow", sid, f"book={bid} due={due}")
            return True, f"Borrow successful! '{title}' (ID: {bid}) borrowed on {borrow_date}. Due date: {due}."
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, "A database error occurred while borrowing. Please try again later."

    def return_book(self, student_id, book_id):
        """Return a borrowed copy. Returns (success, message)."""
        sid, bid = self._clean_ids(student_id, book_id)
        valid, msg = validator.validate_student_id(sid)
        if not valid:
            return False, msg
        valid, msg = validator.validate_book_id(bid)
        if not valid:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT rowid AS rid, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, rowid LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    return False, "No active loan for this book was found on your account."
                return_date = _today()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE rowid = ?",
                    (return_date, loan["rid"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                head = conn.execute(
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState, rowid LIMIT 1",
                    (bid,),
                ).fetchone()
                due = compute_due_date(loan["BorrowTime"])
                overdue = due is not None and return_date > due
                title = book["BookName"] if book else bid

            message = f"Return successful! '{title}' returned on {return_date}."
            if overdue:
                message += f" Note: returned after the due date ({due})."
            log_operation("return", sid, f"book={bid}")
            if head is not None:
                message += (f" Reservation notice: student {head['StudentId']} "
                            f"(queue #{head['BookingState']}) has been notified that a copy is available.")
                log_operation("reservation_notify", head["StudentId"], f"book={bid} queue={head['BookingState']}")
            return True, message
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, "A database error occurred while returning the book. Please try again later."

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is out of stock. Returns (success, message)."""
        sid, bid = self._clean_ids(student_id, book_id)
        valid, msg = validator.validate_student_id(sid)
        if not valid:
            return False, msg
        valid, msg = validator.validate_book_id(bid)
        if not valid:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "Student ID not found. Please register first."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    return False, f"Book ID '{bid}' was not found."
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                ).fetchone():
                    return False, "You already have this book on loan."
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    return False, f"You already have a reservation for this book (queue number {existing['BookingState']})."

                available = int(book["NumCanBorrow"] or 0)
                on_shelf = int(book["NumStorage"] or 0)
                queued = int(book["NumBookinged"] or 0)
                if available > 0 and on_shelf > 0 and queued < available:
                    return False, "This book is currently available. Please borrow it instead of reserving."

                loans = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                total_copies = on_shelf + loans
                if queued >= total_copies:
                    return False, "The reservation queue for this book is full."

                queue_number = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS q FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                ).fetchone()["q"]
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today(), queue_number),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
            log_operation("reserve", sid, f"book={bid} queue={queue_number}")
            return True, (f"Reservation successful! Your queue number for '{title}' is {queue_number}. "
                          "You will be notified when a copy is returned.")
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, "A database error occurred while reserving. Please try again later."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation. Returns (success, message)."""
        sid, bid = self._clean_ids(student_id, book_id)
        try:
            with db_manager.transaction() as conn:
                removed = remove_reservation_tx(conn, sid, bid)
            if not removed:
                return False, "No reservation was found for this book on your account."
            log_operation("cancel_reservation", sid, f"book={bid}")
            return True, "Your reservation has been cancelled."
        except sqlite3.Error as exc:
            log_error("cancel_reservation", str(exc))
            return False, "A database error occurred while cancelling. Please try again later."


borrow_service = BorrowService()
