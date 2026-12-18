"""Circulation service: borrowing, returning, reserving and cancelling reservations."""
import datetime
import sqlite3

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.book_service import assign_reserved_copies
from utils.database import db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.date.today().isoformat()


class BorrowService:
    """Implements the circulation business rules."""

    def _check_identity(self, student_id):
        user = auth_service.current_user
        if user is None:
            return False, "Authentication required: please log in before using circulation functions."
        if not student_id:
            return False, "Student ID is required."
        if student_id != user["StudentId"] and not auth_service.is_admin():
            return False, "Permission denied: you can only manage your own circulation records."
        return True, ""

    def _validate_ids(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        return validator.validate_book_id(book_id)

    def borrow_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, msg = self._check_identity(student_id)
        if not ok:
            log_operation("borrow_denied", student_id or None, msg)
            return False, msg
        ok, msg = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "User not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                if int(book["NumCanBorrow"]) <= 0:
                    return False, (f"Insufficient stock: '{title}' has no available copies. "
                                   "You can reserve it to join the queue.")
                row = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                (student_id, book_id))
                if row is not None and int(row["BorrowState"] or 0) == 1:
                    return False, f"You have already borrowed '{title}'."
                if row is not None and int(row["BookingState"] or 0) > 0:
                    return False, (f"You already hold reservation queue #{row['BookingState']} for "
                                   f"'{title}'. Cancel the reservation before borrowing.")
                limit_key = "admin" if int(user["IsAdmin"] or 0) == 1 else "user"
                limit = BORROW_LIMITS[limit_key]
                active = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                                         "WHERE StudentId = ? AND BorrowState = 1", (student_id,))
                if active and int(active["cnt"]) >= limit:
                    return False, f"Borrowing limit reached: {limit_key} accounts may hold at most {limit} books."
                now, today = _now(), _today()
                if row is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = ? WHERE StudentId = ? AND BookId = ?",
                        (today, now, student_id, book_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState, CreateTime, UpdateTime) VALUES (?, ?, ?, NULL, 1, 0, ?, ?)",
                        (student_id, book_id, today, now, now),
                    )
                conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = ? WHERE BookId = ?",
                             (now, book_id))
                remaining = int(book["NumCanBorrow"]) - 1
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, "A database error occurred while borrowing. Please try again."
        due = (datetime.date.today() + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("borrow_book", student_id, f"borrowed book_id={book_id}")
        return True, (f"Borrow successful! '{title}' is due on {due}. "
                      f"Remaining available copies: {remaining}.")

    def return_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, msg = self._check_identity(student_id)
        if not ok:
            log_operation("return_denied", student_id or None, msg)
            return False, msg
        ok, msg = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                (student_id, book_id))
                if row is None or int(row["BorrowState"] or 0) != 1:
                    return False, "No active loan of this book was found for the given student ID."
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                title = book["BookName"] if book else book_id
                now, today = _now(), _today()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = ? "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, now, student_id, book_id),
                )
                conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = ? WHERE BookId = ?",
                             (now, book_id))
                assigned = assign_reserved_copies(conn, book_id, today, now)
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, "A database error occurred while returning the book. Please try again."
        message = f"Return successful! '{title}' was returned on {today}."
        for queued_student in assigned:
            message += (f" Reservation queue processed: a copy was automatically assigned "
                        f"to student {queued_student}.")
        log_operation("return_book", student_id, f"returned book_id={book_id}")
        return True, message

    def reserve_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, msg = self._check_identity(student_id)
        if not ok:
            return False, msg
        ok, msg = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "User not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                row = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                (student_id, book_id))
                if row is not None and int(row["BorrowState"] or 0) == 1:
                    return False, f"You currently have '{title}' on loan; a reservation is not needed."
                if row is not None and int(row["BookingState"] or 0) > 0:
                    return False, f"You are already in the reservation queue (#{row['BookingState']}) for '{title}'."
                if int(book["NumCanBorrow"]) > 0:
                    return False, f"'{title}' is currently available. Please borrow it directly."
                booked = int(book["NumBookinged"])
                if booked >= int(book["NumStorage"]):
                    return False, "The reservation queue is full: reservations cannot exceed the stock quantity."
                position = booked + 1
                now, today = _now(), _today()
                if row is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 0, BookingState = ?, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = ? WHERE StudentId = ? AND BookId = ?",
                        (position, today, now, student_id, book_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState, CreateTime, UpdateTime) VALUES (?, ?, ?, NULL, 0, ?, ?, ?)",
                        (student_id, book_id, today, position, now, now),
                    )
                conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = ? WHERE BookId = ?",
                             (now, book_id))
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, "A database error occurred while reserving. Please try again."
        log_operation("reserve_book", student_id, f"reserved book_id={book_id} queue#{position}")
        return True, f"Reservation successful for '{title}'. Your queue number is #{position}."

    def cancel_reservation(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, msg = self._check_identity(student_id)
        if not ok:
            return False, msg
        ok, msg = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                (student_id, book_id))
                if row is None or int(row["BookingState"] or 0) <= 0 or int(row["BorrowState"] or 0) == 1:
                    return False, "No pending reservation was found for this book."
                position = int(row["BookingState"])
                now = _now()
                conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
                conn.execute("UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = ? "
                             "WHERE BookId = ? AND BookingState > ?", (now, book_id, position))
                conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = ? WHERE BookId = ?",
                             (now, book_id))
        except sqlite3.Error as exc:
            log_error("cancel_reservation", str(exc))
            return False, "A database error occurred while cancelling. Please try again."
        log_operation("cancel_reservation", student_id, f"cancelled book_id={book_id} queue#{position}")
        return True, "Reservation cancelled. Later reservations moved up in the queue."


borrow_service = BorrowService()
