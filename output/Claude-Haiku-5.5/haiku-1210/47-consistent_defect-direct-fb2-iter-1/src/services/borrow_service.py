"""Circulation service: borrowing, returning and reservation queues."""
import sqlite3
from datetime import date, datetime, timedelta

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_USER)
from services.auth_service import auth_service
from services.context import current_actor
from utils.database import db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _today_text():
    return date.today().isoformat()


def _is_overdue(borrow_text, today=None):
    try:
        borrowed = datetime.strptime(str(borrow_text), "%Y-%m-%d").date()
    except ValueError:
        return False
    return (today or date.today()) > borrowed + timedelta(days=LOAN_PERIOD_DAYS)


def _annotate_loans(rows, active=True):
    """Add DueDate, Overdue and Status fields to loan records."""
    today = date.today()
    for row in rows:
        row["DueDate"] = "-"
        row["Overdue"] = False
        row["Status"] = "On loan" if active else "Returned"
        try:
            borrowed = datetime.strptime(str(row.get("BorrowTime")), "%Y-%m-%d").date()
        except ValueError:
            continue
        due = borrowed + timedelta(days=LOAN_PERIOD_DAYS)
        row["DueDate"] = due.isoformat()
        if active and today > due:
            row["Overdue"] = True
            row["Status"] = "OVERDUE"
    return rows


class BorrowService:
    @staticmethod
    def _normalize(student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message, sid, bid
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message, sid, bid
        return True, "", sid, bid

    def borrow_book(self, student_id, book_id):
        # Section 4.1.2: unauthenticated users cannot access borrowing.
        if not auth_service.is_logged_in():
            log_operation("borrow book", "guest", "denied: no authenticated user")
            return False, "Authentication required: please log in before borrowing a book."

        ok, message, sid, bid = self._normalize(student_id, book_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"Student ID {sid} is not registered. Please register first."
                book = fetch_one(conn, "SELECT BookId, BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."
                if book["NumCanBorrow"] <= 0:
                    return False, (f"'{book['BookName']}' is out of stock. "
                                   f"You can reserve it to join the queue.")

                same = fetch_one(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 1", (sid, bid))["cnt"]
                if same >= MAX_COPIES_PER_USER:
                    return False, (f"'{book['BookName']}' has already been borrowed by this user "
                                   f"(maximum {MAX_COPIES_PER_USER} copy per user).")

                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                active = fetch_one(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))["cnt"]
                if active >= limit:
                    return False, (f"Borrowing limit reached: at most {limit} books per user. "
                                   f"Return a book before borrowing another.")

                reservation = fetch_one(
                    conn, "SELECT LoanId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
                today = _today_text()
                if reservation is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
                        (today, reservation["LoanId"]))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                        (bid, reservation["BookingState"]))
                    conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                                 (bid,))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("borrow book", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR_MESSAGE

        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("borrow book", current_actor(), f"student {sid} borrowed {bid}, due {due}")
        return True, (f"Borrowed '{book['BookName']}' successfully. "
                      f"Borrow date: {today}, due date: {due}.")

    def return_book(self, student_id, book_id):
        ok, message, sid, bid = self._normalize(student_id, book_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                loan = fetch_one(
                    conn, "SELECT LoanId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 1 ORDER BY LoanId LIMIT 1", (sid, bid))
                if loan is None:
                    return False, "No active loan of this book was found for this student ID."
                today = _today_text()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE LoanId = ?", (today, loan["LoanId"]))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumStorage, NumCanBorrow + 1), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                next_reserver = fetch_one(
                    conn, "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                          "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))
        except sqlite3.Error as exc:
            log_error("return book", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR_MESSAGE

        title = book["BookName"] if book else bid
        result = f"Returned '{title}' successfully. Return date: {today}."
        if _is_overdue(loan["BorrowTime"]):
            result += " Note: this book was returned after its due date."
        log_operation("return book", current_actor(), f"student {sid} returned {bid}")
        if next_reserver is not None:
            notice_student = next_reserver["StudentId"]
            result += (f"\nReservation notice: student {notice_student} is first in the queue "
                       f"and has been notified that the book is available.")
            log_operation("reservation notice", notice_student, f"book {bid} is available")
        return True, result

    def reserve_book(self, student_id, book_id):
        ok, message, sid, bid = self._normalize(student_id, book_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, f"Student ID {sid} is not registered."
                book = fetch_one(conn, "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged "
                                       "FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."
                title = book["BookName"]
                if book["NumStorage"] <= 0:
                    return False, f"'{title}' has no copies in the library and cannot be reserved."
                if book["NumCanBorrow"] > 0:
                    return False, f"'{title}' is currently available. Please borrow it instead of reserving."
                existing = fetch_one(
                    conn, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
                if existing is not None:
                    return False, (f"You are already in the reservation queue for '{title}' "
                                   f"(queue number {existing['BookingState']}).")
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, f"The reservation queue for '{title}' is full."
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, _today_text(), position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("reserve book", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR_MESSAGE

        log_operation("reserve book", current_actor(), f"student {sid} reserved {bid}, queue number {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        ok, message, sid, bid = self._normalize(student_id, book_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(
                    conn, "SELECT LoanId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
                if row is None:
                    return False, "You have no reservation for this book."
                conn.execute("DELETE FROM user_book WHERE LoanId = ?", (row["LoanId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                    (bid, row["BookingState"]))
                conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("cancel reservation", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR_MESSAGE

        log_operation("cancel reservation", current_actor(), f"student {sid} cancelled reservation for {bid}")
        return True, "Your reservation has been cancelled."

    def get_active_loans(self, student_id):
        rows = db_manager.execute_query(
            "SELECT ub.LoanId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId",
            (str(student_id or "").strip(),))
        return _annotate_loans(rows, active=True)

    def get_returned_history(self, student_id):
        rows = db_manager.execute_query(
            "SELECT ub.LoanId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
            "ORDER BY ub.ReturnTime DESC, ub.LoanId DESC",
            (str(student_id or "").strip(),))
        return _annotate_loans(rows, active=False)

    def get_user_reservations(self, student_id):
        return db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, ub.BookId, b.BookName, "
            "ub.BorrowTime FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookId, ub.BookingState",
            (str(student_id or "").strip(),))

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.LoanId, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId")
        return _annotate_loans(rows, active=True)

    def get_overdue_loans(self):
        return [row for row in self.get_all_active_loans() if row["Overdue"]]

    def get_all_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name, ub.BookId, b.BookName, "
            "ub.BorrowTime FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")


borrow_service = BorrowService()
