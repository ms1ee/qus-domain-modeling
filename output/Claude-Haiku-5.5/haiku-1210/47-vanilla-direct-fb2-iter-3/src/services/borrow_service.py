"""Circulation services: borrowing, returning and reserving books."""

import datetime
import sqlite3
import threading

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

_CIRCULATION_LOCK = threading.RLock()


def _today():
    return datetime.date.today()


def _get_record(conn, student_id, book_id):
    return conn.execute(
        "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
    ).fetchone()


def _leave_queue(conn, book_id, position):
    """Remove a reservation at `position` from the queue and shift later entries forward."""
    conn.execute(
        "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ?",
        (book_id,),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )


class BorrowService:
    @staticmethod
    def _check_identity(student_id):
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in before borrowing, returning or reserving books."
        if str(student_id or "").strip() != str(current["StudentId"]):
            return False, "You can only perform circulation operations on your own account."
        return True, ""

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        return validator.validate_book_id(book_id)

    # ----- borrowing -------------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        student_id = str(student_id).strip()
        book_id = str(book_id or "").strip()
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        try:
            with _CIRCULATION_LOCK:
                with db_manager.transaction() as conn:
                    user_row = conn.execute(
                        "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,)
                    ).fetchone()
                    if user_row is None:
                        return False, "User account not found."
                    book = conn.execute(
                        "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged "
                        "FROM book WHERE BookId = ?", (book_id,)
                    ).fetchone()
                    if book is None:
                        return False, f"Book '{book_id}' does not exist."
                    record = _get_record(conn, student_id, book_id)
                    if record is not None and record["BorrowState"] == 1:
                        return False, "You have already borrowed this book and have not returned it yet."
                    queue_pos = int(record["BookingState"] or 0) if record is not None else 0

                    if book["NumStorage"] <= 0:
                        return False, "Insufficient stock: this book has no copies (stock quantity 0) and cannot be borrowed."
                    if queue_pos > 0:
                        available = book["NumCanBorrow"] > 0
                    else:
                        available = (book["NumCanBorrow"] - book["NumBookinged"]) > 0
                    if not available:
                        if queue_pos > 0:
                            return False, (f"Insufficient stock: no copy is free yet. Your reservation "
                                           f"is still queued at position {queue_pos}.")
                        if book["NumCanBorrow"] > 0:
                            return False, ("Insufficient stock: the remaining copies are held for users "
                                           "in the reservation queue. Please reserve this book.")
                        return False, ("Insufficient stock: this book is currently out of stock. "
                                       "You can reserve it to join the queue.")

                    limit = MAX_BORROW_ADMIN if int(user_row["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                    active = conn.execute(
                        "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                        (student_id,),
                    ).fetchone()["cnt"]
                    if active >= limit:
                        return False, (f"Borrowing limit reached: you may hold at most {limit} books "
                                       "at a time. Please return a book first.")

                    today = _today().isoformat()
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ?", (book_id,)
                    )
                    if record is None:
                        conn.execute(
                            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                            "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                            (student_id, book_id, today),
                        )
                    else:
                        conn.execute(
                            "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                            "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                            "WHERE StudentId = ? AND BookId = ?",
                            (today, student_id, book_id),
                        )
                    if queue_pos > 0:
                        _leave_queue(conn, book_id, queue_pos)
                    remaining = book["NumCanBorrow"] - 1
                    book_name = book["BookName"]
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed due to a database error. Please try again."

        due = (_today() + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("book_borrow", student_id, f"borrowed book {book_id}")
        return True, (f"Borrowed '{book_name}' successfully. Borrow date: {today}, due date: {due}. "
                      f"Remaining copies available: {remaining}.")

    # ----- returning -------------------------------------------------------------
    def _process_return(self, student_id, book_id):
        try:
            with _CIRCULATION_LOCK:
                with db_manager.transaction() as conn:
                    record = _get_record(conn, student_id, book_id)
                    if record is None or record["BorrowState"] != 1:
                        return False, "No active loan of this book was found for this user."
                    book = conn.execute(
                        "SELECT BookName FROM book WHERE BookId = ?", (book_id,)
                    ).fetchone()
                    book_name = book["BookName"] if book else book_id
                    today = _today()
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), student_id, book_id),
                    )
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (book_id,),
                    )
                    queue_head = conn.execute(
                        "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                        "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                        (book_id,),
                    ).fetchone()
                    due = datetime.date.fromisoformat(record["BorrowTime"]) + \
                        datetime.timedelta(days=LOAN_PERIOD_DAYS)
                    late = today > due
        except (sqlite3.Error, ValueError) as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a database error. Please try again."

        message = f"'{book_name}' returned successfully on {today.isoformat()}."
        if late:
            message += " Note: this loan was returned after its due date."
        if queue_head is not None:
            queue_student = queue_head["StudentId"]
            message += (f" Reservation notice: user {queue_student} (queue position "
                        f"{queue_head['BookingState']}) may now borrow this book.")
            log_operation("reservation_notice", queue_student, f"copy of {book_id} is available")
        log_operation("book_return", student_id, f"returned book {book_id}")
        return True, message

    def return_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        student_id = str(student_id).strip()
        book_id = str(book_id or "").strip()
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        return self._process_return(student_id, book_id)

    def admin_return_book(self, student_id, book_id):
        """Administrator-initiated return on behalf of a user (menus check admin rights)."""
        student_id = str(student_id or "").strip()
        book_id = str(book_id or "").strip()
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        return self._process_return(student_id, book_id)

    # ----- reservations ----------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        student_id = str(student_id).strip()
        book_id = str(book_id or "").strip()
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        try:
            with _CIRCULATION_LOCK:
                with db_manager.transaction() as conn:
                    user_row = conn.execute(
                        "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)
                    ).fetchone()
                    if user_row is None:
                        return False, "User account not found."
                    book = conn.execute(
                        "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged "
                        "FROM book WHERE BookId = ?", (book_id,)
                    ).fetchone()
                    if book is None:
                        return False, f"Book '{book_id}' does not exist."
                    record = _get_record(conn, student_id, book_id)
                    if record is not None and record["BorrowState"] == 1:
                        return False, "You have already borrowed this book; no reservation is needed."
                    if record is not None and int(record["BookingState"] or 0) > 0:
                        return False, (f"You are already in the reservation queue at position "
                                       f"{record['BookingState']}.")
                    free = book["NumCanBorrow"] - book["NumBookinged"]
                    if free > 0:
                        return False, ("Copies are currently available. Please borrow the book "
                                       "directly instead of reserving it.")
                    if book["NumBookinged"] >= book["NumStorage"]:
                        return False, (f"Reservation queue is full: reservations are limited to the "
                                       f"stock quantity ({book['NumStorage']}).")
                    position = int(book["NumBookinged"]) + 1
                    today = _today().isoformat()
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged + 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (book_id,),
                    )
                    if record is None:
                        conn.execute(
                            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                            "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                            (student_id, book_id, today, position),
                        )
                    else:
                        conn.execute(
                            "UPDATE user_book SET BookingState = ?, BorrowState = 0, "
                            "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                            (position, student_id, book_id),
                        )
                    book_name = book["BookName"]
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("book_reserve", student_id, f"reserved book {book_id} at queue {position}")
        return True, (f"Reservation successful for '{book_name}'. Your queue number is {position}.")

    # ----- queries ---------------------------------------------------------------
    def get_user_history(self, student_id):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
            (str(student_id or "").strip(),),
        )
        result = {"borrowed": [], "reservations": [], "returned": []}
        today = _today()
        for row in rows:
            if row["BorrowState"] == 1:
                try:
                    due = datetime.date.fromisoformat(row["BorrowTime"]) + \
                        datetime.timedelta(days=LOAN_PERIOD_DAYS)
                except (TypeError, ValueError):
                    due = today
                row["DueDate"] = due.isoformat()
                row["Overdue"] = "Yes" if today > due else "No"
                result["borrowed"].append(row)
            elif row["BookingState"] and row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["ReturnTime"]:
                result["returned"].append(row)
        return result

    def list_active_loans(self):
        return db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
            "ORDER BY ub.BorrowTime"
        )


borrow_service = BorrowService()
