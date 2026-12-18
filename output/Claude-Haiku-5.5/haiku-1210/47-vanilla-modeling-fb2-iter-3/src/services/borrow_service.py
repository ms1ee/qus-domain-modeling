"""Circulation service: borrowing, returning and reserving books."""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _fetch_one(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchone()


class BorrowService:
    def _authorize(self, student_id, book_id) -> tuple[str | None, str | None, str]:
        """Check login state, ownership and input format. Returns (sid, bid, error)."""
        user = auth_service.current_user
        if user is None:
            return None, None, ("Authentication required: please log in before borrowing, "
                                "returning or reserving books.")
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not user.is_administrator and sid != user.student_id:
            return None, None, "Access denied: you can only manage your own loans and reservations."
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return None, None, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return None, None, message
        return sid, bid, ""

    @staticmethod
    def _leave_queue(cur, book_id: str, position: int) -> None:
        """Remove a queue position: everyone behind it moves up one place."""
        cur.execute(
            "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
            (book_id, position),
        )
        cur.execute(
            "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
            (book_id,),
        )

    def borrow_book(self, student_id, book_id) -> tuple[bool, str]:
        sid, bid, error = self._authorize(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        title = bid
        try:
            with db_manager.transaction() as cur:
                user_row = _fetch_one(cur, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user_row is None:
                    raise BusinessRuleError("User account not found.")
                book_row = _fetch_one(cur, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book_row is None:
                    raise BusinessRuleError("Book not found.")
                title = book_row["BookName"]
                loan = _fetch_one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                queued = int(loan["BookingState"] or 0) if loan is not None else 0
                if loan is not None and int(loan["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(f"Duplicate borrow: you have already borrowed '{title}'.")
                available = int(book_row["NumCanBorrow"] or 0)
                if available <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: no copies of '{title}' are available. You may reserve it instead.")
                if queued == 0 and available <= int(book_row["NumBookinged"] or 0):
                    raise BusinessRuleError(
                        f"All available copies of '{title}' are reserved for users in the queue. "
                        "Please reserve the book instead.")
                limit = MAX_BORROW_ADMIN if int(user_row["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                active = _fetch_one(
                    cur, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if int(active["c"]) >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: at most {limit} books can be borrowed at once. "
                        "Please return a book first.")
                if loan is None:
                    cur.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today.isoformat()),
                    )
                else:
                    cur.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), sid, bid),
                    )
                if queued > 0:
                    self._leave_queue(cur, bid, queued)
                cur.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BORROW", str(exc))
            return False, DB_ERROR_MESSAGE
        due = today + timedelta(days=LOAN_DAYS)
        log_operation("BOOK_BORROW", sid, f"Borrowed {bid} ('{title}'), due {due.isoformat()}")
        return True, (f"Book '{title}' borrowed successfully. Borrow date: {today.isoformat()}, "
                      f"due date: {due.isoformat()}.")

    def return_book(self, student_id, book_id) -> tuple[bool, str]:
        sid, bid, error = self._authorize(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()
        title = bid
        next_student = None
        try:
            with db_manager.transaction() as cur:
                book_row = _fetch_one(cur, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book_row is None:
                    raise BusinessRuleError("Book not found.")
                title = book_row["BookName"]
                loan = _fetch_one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if loan is None or int(loan["BorrowState"] or 0) != 1:
                    raise BusinessRuleError(f"No active loan of '{title}' was found for student {sid}.")
                cur.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                cur.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_row = _fetch_one(
                    cur, "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1", (bid,))
                if next_row is not None:
                    next_student = next_row["StudentId"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("RETURN", str(exc))
            return False, DB_ERROR_MESSAGE
        message = f"Book '{title}' returned successfully on {today}."
        if next_student:
            message += (f" Reservation notice: student {next_student} is first in the queue "
                        "and has been notified.")
            log_system_event("RESERVATION_NOTIFY", f"Book {bid} available for student {next_student}")
        log_operation("BOOK_RETURN", sid, f"Returned {bid} ('{title}')")
        return True, message

    def reserve_book(self, student_id, book_id) -> tuple[bool, str]:
        sid, bid, error = self._authorize(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()
        title = bid
        position = 0
        try:
            with db_manager.transaction() as cur:
                user_row = _fetch_one(cur, "SELECT 1 FROM user WHERE StudentId = ?", (sid,))
                if user_row is None:
                    raise BusinessRuleError("User account not found.")
                book_row = _fetch_one(cur, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book_row is None:
                    raise BusinessRuleError("Book not found.")
                title = book_row["BookName"]
                loan = _fetch_one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if loan is not None and int(loan["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(
                        f"You currently have '{title}' on loan; a reservation is not needed.")
                if loan is not None and int(loan["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue for '{title}' "
                        f"(position {int(loan['BookingState'])}).")
                if int(book_row["NumCanBorrow"] or 0) > 0:
                    raise BusinessRuleError(
                        f"'{title}' has available copies. Please borrow it instead of reserving.")
                reserved = int(book_row["NumBookinged"] or 0)
                storage = int(book_row["NumStorage"] or 0)
                if reserved >= storage:
                    raise BusinessRuleError(
                        "The reservation queue is full: reservations cannot exceed the stock quantity.")
                position = reserved + 1
                if loan is None:
                    cur.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                else:
                    cur.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid),
                    )
                cur.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("RESERVE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_RESERVE", sid, f"Reserved {bid} ('{title}') queue #{position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."


borrow_service = BorrowService()
