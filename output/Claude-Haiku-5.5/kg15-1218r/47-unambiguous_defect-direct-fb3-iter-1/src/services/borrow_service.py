"""Circulation: borrowing, returning, reserving and circulation records."""

import sqlite3
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import (
    DatabaseError,
    cancel_reservation_tx,
    db_manager,
    query_one_tx,
    scalar_tx,
)
from utils.logger import log_error, log_operation
from utils.validators import validator


class BorrowError(Exception):
    """A business-rule violation that should be reported to the user."""


class BorrowService:
    """Circulation operations. All state changes run inside transactions."""

    @staticmethod
    def _normalize(student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, ""

    @staticmethod
    def _verify_identity(student_id):
        """Identity check: a user must be logged in, and non-administrators may
        only operate on their own account."""
        current = auth_service.current_user
        if current is None:
            return False, "Identity check failed: please log in before performing circulation operations."
        if not auth_service.is_admin() and current.get("StudentId") != student_id:
            return False, "You can only perform circulation operations on your own account."
        return True, ""

    @staticmethod
    def _borrow_limit(user_row):
        role = "admin" if int(user_row["IsAdmin"] or 0) == 1 else "user"
        return BORROW_LIMITS[role]

    @staticmethod
    def calculate_due_date(borrow_time):
        """Return the due date (date object) for a borrow date string, or None."""
        try:
            start = datetime.strptime(str(borrow_time), "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return None
        return start + timedelta(days=LOAN_PERIOD_DAYS)

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        sid, bid, msg = self._normalize(student_id, book_id)
        if sid is None:
            return False, msg
        ok, msg = self._verify_identity(sid)
        if not ok:
            return False, msg
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                user = query_one_tx(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BorrowError("Identity check failed: this student ID is not registered.")
                book = query_one_tx(
                    conn,
                    "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                )
                if book is None:
                    raise BorrowError("Book not found. Please check the book ID.")
                record = query_one_tx(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if record and int(record["BorrowState"] or 0) == 1:
                    raise BorrowError("Duplicate borrow: you already have this book on loan. Return it first.")
                limit = self._borrow_limit(user)
                active = scalar_tx(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )
                if active >= limit:
                    raise BorrowError(f"Borrowing limit reached: at most {limit} books can be on loan at once.")
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise BorrowError(
                        f"Insufficient stock: '{book['BookName']}' has no copies available. You can reserve it instead."
                    )
                position = int(record["BookingState"] or 0) if record else 0
                if position == 0 and int(book["NumCanBorrow"]) <= int(book["NumBookinged"]):
                    raise BorrowError("All available copies are held for users in the reservation queue.")
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if position > 0:
                    cancel_reservation_tx(conn, sid, bid, position)
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                book_name = book["BookName"]
        except BorrowError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("borrow", str(exc))
            return False, "Borrow failed due to a database error. Please try again."
        due = self.calculate_due_date(today)
        log_operation("borrow", sid, f"book={bid}, due={due.isoformat()}")
        return True, f"Borrow successful! '{book_name}' is due on {due.isoformat()}."

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid, bid, msg = self._normalize(student_id, book_id)
        if sid is None:
            return False, msg
        ok, msg = self._verify_identity(sid)
        if not ok:
            return False, msg
        today = date.today().isoformat()
        next_user = None
        try:
            with db_manager.transaction() as conn:
                record = query_one_tx(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if record is None or int(record["BorrowState"] or 0) != 1:
                    raise BorrowError("No active loan found for this student and book.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                head = query_one_tx(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                next_user = head["StudentId"] if head else None
                book = query_one_tx(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
        except BorrowError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("return", str(exc))
            return False, "Return failed due to a database error. Please try again."
        name = book["BookName"] if book else bid
        message = f"Return successful! '{name}' is back in stock and the return time has been recorded."
        if next_user:
            message += f" Notification: the next reservation holder ({next_user}) may now borrow this book."
        log_operation("return", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book with no free copies. Returns (bool, message)."""
        sid, bid, msg = self._normalize(student_id, book_id)
        if sid is None:
            return False, msg
        ok, msg = self._verify_identity(sid)
        if not ok:
            return False, msg
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                user = query_one_tx(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BorrowError("Identity check failed: this student ID is not registered.")
                book = query_one_tx(
                    conn, "SELECT BookId, BookName, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                )
                if book is None:
                    raise BorrowError("Book not found. Please check the book ID.")
                record = query_one_tx(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if record and int(record["BorrowState"] or 0) == 1:
                    raise BorrowError("You already have this book on loan; a reservation is not needed.")
                if record and int(record["BookingState"] or 0) > 0:
                    raise BorrowError(
                        f"You are already in the reservation queue (queue number {record['BookingState']})."
                    )
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise BorrowError("Copies are currently available. Please borrow the book directly.")
                on_loan = scalar_tx(
                    conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )
                if int(book["NumBookinged"] or 0) >= on_loan:
                    raise BorrowError("Reservation capacity reached: all copies on loan are already reserved.")
                position = scalar_tx(
                    conn, "SELECT COALESCE(MAX(BookingState), 0) + 1 FROM user_book WHERE BookId = ?", (bid,)
                )
                if record:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                book_name = book["BookName"]
        except BorrowError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("reserve", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("reserve", sid, f"book={bid}, queue={position}")
        return True, f"Reservation successful for '{book_name}'. Your queue number is {position}."

    def get_user_circulation(self, student_id):
        """Return current loans, reservations and returned history for a user."""
        result = {"current": [], "reservations": [], "history": []}
        sid = str(student_id or "").strip()
        if not sid:
            return result
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, b.BookName, b.Auth, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
            (sid,),
        )
        today = date.today()
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                due = self.calculate_due_date(row["BorrowTime"])
                row["DueDate"] = due.isoformat() if due else "-"
                row["Overdue"] = bool(due and today > due)
                result["current"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                result["reservations"].append(row)
            elif row["ReturnTime"]:
                result["history"].append(row)
        return result

    def get_overdue_loans(self):
        """Return all active loans past their due date."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        today = date.today()
        overdue = []
        for row in rows:
            due = self.calculate_due_date(row["BorrowTime"])
            if due and today > due:
                row["DueDate"] = due.isoformat()
                overdue.append(row)
        return overdue


borrow_service = BorrowService()
