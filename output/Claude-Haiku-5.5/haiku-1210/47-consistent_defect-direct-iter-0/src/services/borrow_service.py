"""Circulation service: borrowing, returning, reservation queues and loan history."""
import datetime
import sqlite3

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_USER_PER_BOOK)
from services.auth_service import auth_service
from utils.database import db_manager, fetch_count, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR = "A database error occurred. Please try again later."


def _text(value):
    return "" if value is None else str(value).strip()


def _today():
    return datetime.date.today()


def _parse_date(value):
    if value is None:
        return None
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _due_info(borrow_time):
    """Return (due date string or None, overdue flag)."""
    start = _parse_date(borrow_time)
    if start is None:
        return None, False
    due = start + datetime.timedelta(days=LOAN_PERIOD_DAYS)
    return due.isoformat(), _today() > due


def _annotate(rows):
    for row in rows:
        due, overdue = _due_info(row.get("BorrowTime"))
        row["DueDate"] = due or "-"
        row["Overdue"] = "YES" if overdue else "no"
    return rows


class BorrowService:
    """Implements borrow, return and reservation business rules."""

    @staticmethod
    def _check_ids(student_id, book_id=None):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        if book_id is not None:
            ok, msg = validator.validate_book_id(book_id)
            if not ok:
                return False, msg
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        student_id, book_id = _text(student_id), _text(book_id)
        ok, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        today = _today().isoformat()
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?",
                                 (student_id,))
                if user is None:
                    return False, "User not found. Please check the student ID."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, f"Book '{book_id}' does not exist."
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                active = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book "
                                           "WHERE StudentId = ? AND BorrowState = 1", (student_id,))
                if active >= limit:
                    return False, (f"Borrowing limit reached: you may hold at most {limit} books "
                                   "at the same time. Please return a book first.")
                same = fetch_count(conn, "SELECT COUNT(*) AS c FROM user_book "
                                         "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                                   (student_id, book_id))
                if same >= MAX_COPIES_PER_USER_PER_BOOK:
                    return False, (f"This book has already been borrowed by you ({same} copies, "
                                   f"the maximum of {MAX_COPIES_PER_USER_PER_BOOK} per user).")
                title = book["BookName"]
                available = int(book["NumCanBorrow"] or 0)
                booked = int(book["NumBookinged"] or 0)
                reservation = fetch_one(
                    conn, "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? "
                          "AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (student_id, book_id))
                if reservation is not None:
                    position = int(reservation["BookingState"])
                    if available <= 0 or position != 1:
                        return False, (f"You are number {position} in the reservation queue for this "
                                       "book. Please wait until you are first in line and a copy is free.")
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, reservation["RecordId"]))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0", (book_id,))
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                        "NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ?", (book_id,))
                else:
                    if available <= 0:
                        return False, ("Insufficient stock: this book is currently out of stock. "
                                       "You can reserve it instead.")
                    if available - booked <= 0:
                        return False, ("Insufficient stock: all available copies are held for users "
                                       "waiting in the reservation queue.")
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, 1, 0)", (student_id, book_id, today))
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, DB_ERROR
        due, _ = _due_info(today)
        log_operation("borrow_book", student_id, f"book={book_id} due={due}")
        return True, (f"Borrowing successful: '{title}' (ID: {book_id}). "
                      f"Borrowed on {today}; due date {due}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book and process the reservation queue. Returns (bool, str)."""
        student_id, book_id = _text(student_id), _text(book_id)
        ok, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        today = _today()
        try:
            with db_manager.transaction() as conn:
                loan = fetch_one(
                    conn, "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? "
                          "AND BookId = ? AND BorrowState = 1 ORDER BY RecordId LIMIT 1",
                    (student_id, book_id))
                if loan is None:
                    return False, "No active loan of this book was found for this student."
                borrow_date = _parse_date(loan["BorrowTime"]) or today
                return_date = max(today, borrow_date)
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (return_date.isoformat(), loan["RecordId"]))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                next_user = fetch_one(
                    conn, "SELECT ur.StudentId, u.Name FROM user_book ur "
                          "LEFT JOIN user u ON u.StudentId = ur.StudentId "
                          "WHERE ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState = 1",
                    (book_id,))
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, DB_ERROR
        title = book["BookName"] if book else book_id
        overdue_days = (return_date - borrow_date).days - LOAN_PERIOD_DAYS
        message = f"Return successful: '{title}' returned on {return_date.isoformat()}."
        if overdue_days > 0:
            message += f" The book was overdue by {overdue_days} day(s)."
        if next_user:
            name = next_user["Name"] or next_user["StudentId"]
            message += f" Reservation notice: {name} (queue position 1) may now borrow this book."
        log_operation("return_book", student_id, f"book={book_id} return_date={return_date}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        student_id, book_id = _text(student_id), _text(book_id)
        ok, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        today = _today().isoformat()
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "User not found. Please check the student ID."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, f"Book '{book_id}' does not exist."
                existing = fetch_one(
                    conn, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 0 AND BookingState > 0", (student_id, book_id))
                if existing is not None:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {existing['BookingState']}).")
                available = int(book["NumCanBorrow"] or 0)
                booked = int(book["NumBookinged"] or 0)
                storage = int(book["NumStorage"] or 0)
                if available - booked > 0:
                    return False, "Copies are currently available. Please borrow the book directly."
                if storage <= 0 or booked >= storage:
                    return False, "The reservation queue is full (maximum equals the stock quantity)."
                position = fetch_count(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                          "AND BorrowState = 0 AND BookingState > 0", (book_id,)) + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)", (student_id, book_id, today, position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, DB_ERROR
        log_operation("reserve_book", student_id, f"book={book_id} queue={position}")
        return True, (f"Reservation successful for '{book['BookName']}'. "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        """Cancel an active reservation and close the gap in the queue."""
        student_id, book_id = _text(student_id), _text(book_id)
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(
                    conn, "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? "
                          "AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (student_id, book_id))
                if row is None:
                    return False, "No active reservation was found for this book."
                position = int(row["BookingState"])
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (book_id, position))
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            log_error("cancel_reservation", str(exc))
            return False, DB_ERROR
        log_operation("cancel_reservation", student_id, f"book={book_id}")
        return True, "Your reservation has been cancelled."

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a student."""
        rows = db_manager.execute_query(
            "SELECT ur.RecordId, ur.BookId, b.BookName, ur.BorrowTime, ur.ReturnTime, "
            "ur.BorrowState, ur.BookingState FROM user_book ur "
            "LEFT JOIN book b ON b.BookId = ur.BookId WHERE ur.StudentId = ? "
            "ORDER BY ur.RecordId DESC", (_text(student_id),))
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                due, overdue = _due_info(row["BorrowTime"])
                row["DueDate"] = due or "-"
                row["Overdue"] = "YES" if overdue else "no"
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                row["QueuePosition"] = row["BookingState"]
                result["reserved"].append(row)
            else:
                result["returned"].append(row)
        return result

    def get_active_loans(self):
        """All currently borrowed copies with due dates and overdue flags."""
        rows = db_manager.execute_query(
            "SELECT ur.StudentId, ur.BookId, b.BookName, ur.BorrowTime FROM user_book ur "
            "LEFT JOIN book b ON b.BookId = ur.BookId WHERE ur.BorrowState = 1 "
            "ORDER BY ur.BorrowTime, ur.RecordId")
        return _annotate(rows)

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Overdue"] == "YES"]

    def get_all_reservations(self):
        """All reservation queue entries ordered by book and queue position."""
        return db_manager.execute_query(
            "SELECT ur.BookId, b.BookName, ur.StudentId, ur.BookingState AS QueuePosition, "
            "ur.BorrowTime AS RequestDate FROM user_book ur "
            "LEFT JOIN book b ON b.BookId = ur.BookId "
            "WHERE ur.BorrowState = 0 AND ur.BookingState > 0 "
            "ORDER BY ur.BookId, ur.BookingState")

    def count_active_loans(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        return int(rows[0]["c"]) if rows else 0


borrow_service = BorrowService()
