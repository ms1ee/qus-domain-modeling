"""Circulation service: borrowing, returning, reservation queue and circulation history."""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _fetch_one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


class BorrowService:
    """Inventory model: NumStorage is the shelf stock and NumCanBorrow the available copies;
    both change together on borrow and return. Copies on loan = active loan records."""

    def _db_error(self, operation, exc):
        log_error(operation, str(exc))
        return False, "A database error occurred. Please try again later."

    @staticmethod
    def _today():
        return date.today().isoformat()

    @staticmethod
    def _due_date(borrow_time):
        return (date.fromisoformat(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()

    def _validate_ids(self, student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        if user_service.get_user_by_id(student_id) is None:
            return False, "User not found."
        if book_service.get_book_by_id(book_id) is None:
            return False, "Book not found."
        return True, ""

    def _fulfil_next_reservation(self, conn, book_id, today):
        """Assign the returned copy to the first reservation in the queue. Returns student ID or None."""
        nxt = _fetch_one(conn,
                         "SELECT * FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                         "AND BookingState > 0 ORDER BY BookingState ASC, RecordId ASC LIMIT 1",
                         (book_id,))
        if nxt is None:
            return None
        conn.execute(
            "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
            "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
            (today, nxt["RecordId"]))
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0", (book_id,))
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,))
        return nxt["StudentId"]

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        try:
            ok, message = self._validate_ids(student_id, book_id)
            if not ok:
                return False, message
            today = self._today()
            with db_manager.transaction() as conn:
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                if book["NumCanBorrow"] <= 0:
                    return False, ("Insufficient stock: no copies of this book are currently "
                                   "available. You can reserve it instead.")
                active = _fetch_one(conn,
                                    "SELECT COUNT(*) AS c FROM user_book "
                                    "WHERE StudentId = ? AND BorrowState = 1", (student_id,))["c"]
                if active >= MAX_BORROW_LIMIT:
                    return False, (f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} "
                                   "books. Please return a book first.")
                duplicate = _fetch_one(conn,
                                       "SELECT RecordId FROM user_book WHERE StudentId = ? "
                                       "AND BookId = ? AND BorrowState = 1", (student_id, book_id))
                if duplicate is not None:
                    return False, "You have already borrowed this book."
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                    "BookingState) VALUES (?, ?, ?, NULL, 1, 0)", (student_id, book_id, today))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
                book_name = book["BookName"]
        except sqlite3.Error as exc:
            return self._db_error("BORROW", exc)
        log_operation("BORROW", student_id, f"borrowed book {book_id}")
        return True, (f"Book '{book_name}' borrowed successfully. Borrow date: {today}, "
                      f"due date: {self._due_date(today)}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book and process the reservation queue. Returns (success, message)."""
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        try:
            ok, message = self._validate_ids(student_id, book_id)
            if not ok:
                return False, message
            today = self._today()
            with db_manager.transaction() as conn:
                loan = _fetch_one(conn,
                                  "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                                  "AND BorrowState = 1", (student_id, book_id))
                if loan is None:
                    return False, "No active loan of this book was found for this student."
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today, loan["RecordId"]))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
                next_student = self._fulfil_next_reservation(conn, book_id, today)
        except sqlite3.Error as exc:
            return self._db_error("RETURN", exc)
        log_operation("RETURN", student_id, f"returned book {book_id}")
        message = f"Book returned successfully. Return date: {today}."
        if next_student:
            log_operation("RESERVATION_FULFILLED", next_student,
                          f"book {book_id} assigned from reservation queue")
            message += (f" The book was automatically assigned to the next student in the "
                        f"reservation queue ({next_student}), who has been notified.")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        position = None
        try:
            ok, message = self._validate_ids(student_id, book_id)
            if not ok:
                return False, message
            today = self._today()
            with db_manager.transaction() as conn:
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                if book["NumCanBorrow"] > 0:
                    return False, "This book is currently available. Please borrow it directly."
                copies_on_loan = _fetch_one(conn,
                                            "SELECT COUNT(*) AS c FROM user_book "
                                            "WHERE BookId = ? AND BorrowState = 1", (book_id,))["c"]
                if copies_on_loan <= 0:
                    return False, "This book has no copies in the library."
                existing = _fetch_one(conn,
                                      "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                                      "AND (BorrowState = 1 OR BookingState > 0)",
                                      (student_id, book_id))
                if existing is not None:
                    return False, "You already have an active loan or reservation for this book."
                if book["NumBookinged"] >= copies_on_loan:
                    return False, "The reservation queue for this book is full."
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                    "BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, today, position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            return self._db_error("RESERVE", exc)
        log_operation("RESERVE", student_id, f"reserved book {book_id} at queue {position}")
        return True, f"Reservation successful. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation and shift the queue. Returns (success, message)."""
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                reservation = _fetch_one(conn,
                                         "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                                         "AND BorrowState = 0 AND BookingState > 0",
                                         (student_id, book_id))
                if reservation is None:
                    return False, "No reservation was found for this book."
                position = reservation["BookingState"]
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (book_id, position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            return self._db_error("CANCEL_RESERVATION", exc)
        log_operation("CANCEL_RESERVATION", student_id, f"cancelled reservation for book {book_id}")
        return True, "Reservation cancelled successfully."

    def _annotate(self, row):
        item = dict(row)
        item["DueDate"] = None
        item["Overdue"] = False
        if row.get("BorrowState") == 1 and row.get("BorrowTime"):
            try:
                due = date.fromisoformat(str(row["BorrowTime"])[:10]) + timedelta(days=LOAN_PERIOD_DAYS)
                item["DueDate"] = due.isoformat()
                item["Overdue"] = date.today() > due
            except ValueError:
                pass
        return item

    def get_user_history(self, student_id):
        """Return current loans, reservations and past returns for a user."""
        rows = db_manager.execute_query(
            "SELECT ub.*, b.BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.RecordId DESC", (str(student_id).strip(),))
        history = {"borrowed": [], "reservations": [], "returned": []}
        for row in rows:
            item = self._annotate(row)
            if row["BorrowState"] == 1:
                history["borrowed"].append(item)
            elif row["BookingState"] and row["BookingState"] > 0:
                history["reservations"].append(item)
            else:
                history["returned"].append(item)
        return history

    def list_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.*, b.BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId")
        return [self._annotate(row) for row in rows]

    def list_reservations(self):
        rows = db_manager.execute_query(
            "SELECT ub.*, b.BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")
        return [dict(row) for row in rows]


borrow_service = BorrowService()
