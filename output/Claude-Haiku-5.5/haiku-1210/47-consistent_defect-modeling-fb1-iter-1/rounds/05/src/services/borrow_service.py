"""Circulation logic: borrowing, returning, reservation queue and loan history.

Inventory model:
  NumStorage   - stock quantity (copies in the library); decreases on borrow, increases on return.
  NumCanBorrow - copies available for loan; kept equal to NumStorage in the same transaction.
  NumBookinged - number of active reservations (queue length).
Total copies of a book = NumStorage + copies currently on loan.
"""
import datetime

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_BOOK)
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_one, fetch_scalar, safe_db
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def _today():
    return datetime.date.today().isoformat()


def _due_date(borrow_date):
    start = datetime.date.fromisoformat(str(borrow_date))
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _limit_for(user):
    return MAX_BORROW_ADMIN if int(user.get("IsAdmin") or 0) == 1 else MAX_BORROW_REGULAR


class BorrowService:
    @staticmethod
    def _check_ids(student_id, book_id):
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(book_id)
        if not ok:
            return False, err
        return True, ""

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (success, message)."""
        ok, err = self._check_ids(student_id, book_id)
        if not ok:
            return False, err
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, f"Student ID {sid} is not registered."
        limit = _limit_for(user)
        today = _today()
        with db_manager.transaction() as conn:
            book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if book is None:
                return False, f"No book with ID {bid} was found."
            reservation = fetch_one(
                conn,
                "SELECT Id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BookingState > 0 AND BorrowState = 0", (sid, bid))
            position = int(reservation["BookingState"]) if reservation else 0
            available = int(book["NumCanBorrow"])
            if position:
                if available < position:
                    return False, (f"You are number {position} in the reservation queue; "
                                   f"no copy is available for you yet.")
            else:
                if available <= 0:
                    return False, ("Insufficient stock: no copies of this book are available. "
                                   "You may reserve it instead.")
                if available - int(book["NumBookinged"]) <= 0:
                    return False, ("All available copies are reserved for users in the queue. "
                                   "You may reserve it instead.")
            copies = fetch_scalar(
                conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                (sid, bid))
            if copies >= MAX_COPIES_PER_BOOK:
                return False, (f"You have already borrowed this book ({copies} copies; "
                               f"the maximum is {MAX_COPIES_PER_BOOK} per user).")
            active = fetch_scalar(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                  (sid,))
            if active >= limit:
                return False, f"Borrowing limit reached: you already have {active} book(s) on loan (maximum {limit})."
            if reservation:
                conn.execute(
                    "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE Id = ?", (today, reservation["Id"]))
                conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                             "WHERE BookId = ? AND BookingState > ?", (bid, position))
                conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
            else:
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))
            conn.execute(
                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
            title = book["BookName"]
        due = _due_date(today)
        log_operation("BORROW", sid, f"Borrowed '{title}' ({bid}); due {due}")
        return True, f"Borrowed '{title}' successfully. Borrow date: {today}, due date: {due}."

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def return_book(self, student_id, book_id):
        ok, err = self._check_ids(student_id, book_id)
        if not ok:
            return False, err
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = _today()
        with db_manager.transaction() as conn:
            loan = fetch_one(
                conn,
                "SELECT Id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime, Id LIMIT 1", (sid, bid))
            if loan is None:
                return False, "No active loan of this book was found for this student ID."
            conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                         "WHERE Id = ?", (today, loan["Id"]))
            conn.execute(
                "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
            book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
            nxt = fetch_one(
                conn,
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0 "
                "ORDER BY BookingState LIMIT 1", (bid,))
        title = book["BookName"] if book else bid
        message = f"Returned '{title}' successfully on {today}. Stock updated."
        log_operation("RETURN", sid, f"Returned '{title}' ({bid})")
        if nxt:
            message += f" Next in the reservation queue: student {nxt['StudentId']}."
            log_system_event("RESERVATION_READY", f"Book {bid} available for queued student {nxt['StudentId']}")
        return True, message

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def reserve_book(self, student_id, book_id):
        ok, err = self._check_ids(student_id, book_id)
        if not ok:
            return False, err
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        if user_service.get_user_by_id(sid) is None:
            return False, f"Student ID {sid} is not registered."
        today = _today()
        with db_manager.transaction() as conn:
            book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if book is None:
                return False, f"No book with ID {bid} was found."
            duplicate = fetch_one(
                conn,
                "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BookingState > 0 AND BorrowState = 0", (sid, bid))
            if duplicate:
                return False, f"You are already in the reservation queue (number {duplicate['BookingState']})."
            if int(book["NumCanBorrow"]) > int(book["NumBookinged"]):
                return False, "Copies are currently available; please borrow the book directly."
            on_loan = fetch_scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1",
                                   (bid,))
            total_copies = int(book["NumStorage"]) + int(on_loan)
            # Out-of-stock books (no copies at all) accept queue entries; otherwise the queue
            # cannot exceed the number of copies.
            if total_copies > 0 and int(book["NumBookinged"]) >= total_copies:
                return False, "The reservation queue is full (reservations cannot exceed the number of copies)."
            position = fetch_scalar(
                conn,
                "SELECT COALESCE(MAX(BookingState), 0) FROM user_book WHERE BookId = ? "
                "AND BookingState > 0 AND BorrowState = 0", (bid,)) + 1
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, today, position))
            conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                         "WHERE BookId = ?", (bid,))
            title = book["BookName"]
        log_operation("RESERVE", sid, f"Reserved '{title}' ({bid}) at queue position {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    @safe_db(lambda: None)
    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a student."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.Id, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.Id DESC", (sid,))
        today = _today()
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                due = _due_date(row["BorrowTime"])
                row["DueDate"] = due
                row["Overdue"] = due < today
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append(row)
            else:
                result["returned"].append(row)
        return result

    @safe_db(lambda: [])
    def list_active_loans(self):
        """All current loans (administrator view) with due dates and overdue flags."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.Id")
        today = _today()
        for row in rows:
            due = _due_date(row["BorrowTime"])
            row["DueDate"] = due
            row["Status"] = "OVERDUE" if due < today else "On loan"
        return rows


borrow_service = BorrowService()
