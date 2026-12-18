"""Circulation: borrowing, returning, reservations and circulation queries."""

import datetime

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_USER_PER_BOOK)
from models.loan import Loan
from services.user_service import current_actor, user_service
from utils.database import db_manager, db_safe, fetch_rows, renumber_reservation_queue
from utils.logger import log_operation, log_system_event
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."

_LOAN_QUERY = ("SELECT ub.*, b.BookName AS BookName FROM user_book ub "
               "JOIN book b ON b.BookKey = ub.BookKey")


def _today():
    return datetime.date.today().isoformat()


def _book_rows(conn, book_id):
    return fetch_rows(conn, "SELECT * FROM book WHERE BookId = ? ORDER BY BookKey", (book_id,))


class BorrowService:
    """Service methods do not check permissions; menus check roles before calling."""

    @staticmethod
    def borrow_limit_for(user):
        return MAX_BORROW_ADMIN if user.admin else MAX_BORROW_REGULAR

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return None, None, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return None, None, error
        return str(student_id).strip(), str(book_id).strip(), ""

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Checks identity, stock, duplicate-copy and borrowing limits in order."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, f"Student ID '{sid}' is not registered. Please register first."

        today = _today()
        with db_manager.transaction() as conn:
            rows = _book_rows(conn, bid)
            if not rows:
                return False, f"Book ID '{bid}' does not exist."
            title = rows[0]["BookName"]
            total_available = sum(int(row["NumCanBorrow"] or 0) for row in rows)
            if total_available <= 0:
                return False, (f"Insufficient stock: '{title}' has no copies available now. "
                               f"You can reserve it instead.")

            same_book = fetch_rows(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                                         "AND BookId = ? AND BorrowState = 1", (sid, bid))[0]["c"]
            if same_book >= MAX_COPIES_PER_USER_PER_BOOK:
                return False, (f"This book has already been borrowed by you "
                               f"(limit: {MAX_COPIES_PER_USER_PER_BOOK} copies per book).")

            total = fetch_rows(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? "
                                     "AND BorrowState = 1", (sid,))[0]["c"]
            limit = self.borrow_limit_for(user)
            if total >= limit:
                return False, (f"Borrowing limit reached: you may hold at most {limit} books "
                               f"and currently hold {total}. Return a book first.")

            chosen_key = next(row["BookKey"] for row in rows if int(row["NumCanBorrow"] or 0) > 0)
            pending = fetch_rows(conn, "SELECT LoanId, BookKey, BookId FROM user_book WHERE StudentId = ? "
                                       "AND BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                                       "ORDER BY BookingState LIMIT 1", (sid, bid))
            note = ""
            if pending:
                conn.execute("UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                             "ReturnTime = NULL, BookKey = ?, UpdateTime = CURRENT_TIMESTAMP "
                             "WHERE LoanId = ?", (today, chosen_key, pending[0]["LoanId"]))
                conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookKey = ?",
                             (pending[0]["BookKey"],))
                renumber_reservation_queue(conn, bid)
                note = " Your reservation was fulfilled."
            else:
                conn.execute("INSERT INTO user_book (StudentId, BookId, BookKey, BorrowTime, ReturnTime, "
                             "BorrowState, BookingState) VALUES (?, ?, ?, ?, NULL, 1, 0)",
                             (sid, bid, chosen_key, today))
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE BookKey = ?", (chosen_key,))

        due = (datetime.date.fromisoformat(today) + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BOOK_BORROW", sid, f"borrowed book {bid}, due {due}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}) borrowed by {sid}. "
                      f"Due date: {due}.{note}")

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def return_book(self, student_id, book_id):
        """Return one borrowed copy, restoring availability and reporting the next reservation."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        today = _today()
        with db_manager.transaction() as conn:
            loans = fetch_rows(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                                     "AND BorrowState = 1 ORDER BY BorrowTime, LoanId LIMIT 1",
                               (sid, bid))
            if not loans:
                return False, f"No active loan of book '{bid}' was found for student '{sid}'."
            title_rows = fetch_rows(conn, "SELECT BookName FROM book WHERE BookId = ? "
                                          "ORDER BY BookKey LIMIT 1", (bid,))
            title = title_rows[0]["BookName"] if title_rows else bid
            conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
                         (today, loans[0]["LoanId"]))
            conn.execute("UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE BookKey = ?", (loans[0]["BookKey"],))
            next_rows = fetch_rows(conn, "SELECT StudentId FROM user_book WHERE BookId = ? "
                                         "AND BorrowState = 0 AND BookingState > 0 "
                                         "ORDER BY BookingState LIMIT 1", (bid,))
        next_reader = next_rows[0]["StudentId"] if next_rows else None
        log_operation("BOOK_RETURN", sid, f"returned book {bid}")
        message = f"Return successful! '{title}' (ID: {bid}) returned by {sid}."
        if next_reader:
            log_system_event("RESERVATION_NOTICE",
                             f"book {bid} available; notify student {next_reader} (queue head)")
            message += f" Notice: student {next_reader} is first in the reservation queue."
        return True, message

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that has no available copies."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        if user_service.get_user_by_id(sid) is None:
            return False, f"Student ID '{sid}' is not registered. Please register first."
        today = _today()
        with db_manager.transaction() as conn:
            rows = _book_rows(conn, bid)
            if not rows:
                return False, f"Book ID '{bid}' does not exist."
            title = rows[0]["BookName"]
            total_available = sum(int(row["NumCanBorrow"] or 0) for row in rows)
            if total_available > 0:
                return False, (f"'{title}' has {total_available} copy(ies) available. "
                               f"Please borrow it directly instead of reserving.")
            total_storage = sum(int(row["NumStorage"] or 0) for row in rows)
            pending_total = fetch_rows(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                                             "AND BorrowState = 0 AND BookingState > 0", (bid,))[0]["c"]
            if pending_total >= total_storage:
                return False, (f"The reservation queue for '{title}' is full "
                               f"(maximum {total_storage}).")
            existing = fetch_rows(conn, "SELECT LoanId FROM user_book WHERE StudentId = ? AND BookId = ? "
                                        "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
            if existing:
                return False, "You already have a reservation for this book."
            chosen = next((row for row in rows if int(row["NumBookinged"] or 0) < int(row["NumStorage"] or 0)),
                          None)
            if chosen is None:
                return False, f"The reservation queue for '{title}' is full."
            position = pending_total + 1
            conn.execute("INSERT INTO user_book (StudentId, BookId, BookKey, BorrowTime, ReturnTime, "
                         "BorrowState, BookingState) VALUES (?, ?, ?, ?, NULL, 0, ?)",
                         (sid, bid, chosen["BookKey"], today, position))
            conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1, "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE BookKey = ?", (chosen["BookKey"],))
        log_operation("BOOK_RESERVE", sid, f"reserved book {bid}, queue #{position}")
        return True, (f"Reservation successful! You are number {position} in the reservation "
                      f"queue for '{title}' (ID: {bid}).")

    @db_safe(default=(False, DB_ERROR_MESSAGE))
    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        with db_manager.transaction() as conn:
            rows = fetch_rows(conn, "SELECT LoanId, BookKey FROM user_book WHERE StudentId = ? "
                                    "AND BookId = ? AND BorrowState = 0 AND BookingState > 0 LIMIT 1",
                              (sid, bid))
            if not rows:
                return False, "No active reservation for this book was found for that student ID."
            conn.execute("DELETE FROM user_book WHERE LoanId = ?", (rows[0]["LoanId"],))
            conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookKey = ?",
                         (rows[0]["BookKey"],))
            renumber_reservation_queue(conn, bid)
        log_operation("BOOK_RESERVE_CANCEL", current_actor(), f"cancelled reservation of {bid} by {sid}")
        return True, f"Reservation for book '{bid}' cancelled."

    @db_safe(default=list)
    def get_user_loans(self, student_id):
        """Books the user currently holds."""
        rows = db_manager.execute_query(_LOAN_QUERY + " WHERE ub.StudentId = ? AND ub.BorrowState = 1 "
                                        "ORDER BY ub.BorrowTime, ub.LoanId", (str(student_id).strip(),))
        return [Loan.from_row(row) for row in rows]

    @db_safe(default=None)
    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a user, or None."""
        rows = db_manager.execute_query(_LOAN_QUERY + " WHERE ub.StudentId = ? "
                                        "ORDER BY ub.BorrowTime DESC, ub.LoanId DESC",
                                        (str(student_id).strip(),))
        loans = [Loan.from_row(row) for row in rows]
        return {
            "borrowed": [loan for loan in loans if loan.is_borrowed],
            "reserved": [loan for loan in loans if loan.is_reservation],
            "returned": [loan for loan in loans if not loan.is_borrowed and not loan.is_reservation],
        }

    @db_safe(default=list)
    def get_all_active_loans(self):
        rows = db_manager.execute_query(_LOAN_QUERY + " WHERE ub.BorrowState = 1 "
                                        "ORDER BY ub.BorrowTime, ub.LoanId")
        return [Loan.from_row(row) for row in rows]

    @db_safe(default=list)
    def get_overdue_loans(self):
        cutoff = (datetime.date.today() - datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        rows = db_manager.execute_query(_LOAN_QUERY + " WHERE ub.BorrowState = 1 AND ub.BorrowTime < ? "
                                        "ORDER BY ub.BorrowTime, ub.LoanId", (cutoff,))
        return [Loan.from_row(row) for row in rows]

    @db_safe(default=list)
    def get_reservation_queue(self):
        rows = db_manager.execute_query(_LOAN_QUERY + " WHERE ub.BorrowState = 0 AND ub.BookingState > 0 "
                                        "ORDER BY ub.BookId, ub.BookingState")
        return [Loan.from_row(row) for row in rows]


borrow_service = BorrowService()
