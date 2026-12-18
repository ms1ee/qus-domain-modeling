"""Circulation service: borrowing, returning, reserving and cancelling reservations."""
from datetime import date, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DB_ERRORS, DB_FAIL_MESSAGE, BusinessRuleError, db_manager, fetch_one
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

UPSERT_LOAN = (
    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
    "VALUES (?, ?, ?, NULL, 1, 0) "
    "ON CONFLICT(StudentId, BookId) DO UPDATE SET BorrowTime = excluded.BorrowTime, "
    "ReturnTime = NULL, BorrowState = 1, BookingState = 0, CreateTime = CURRENT_TIMESTAMP, "
    "UpdateTime = CURRENT_TIMESTAMP"
)

UPSERT_RESERVATION = (
    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
    "VALUES (?, ?, ?, NULL, 0, ?) "
    "ON CONFLICT(StudentId, BookId) DO UPDATE SET BorrowTime = excluded.BorrowTime, "
    "ReturnTime = NULL, BorrowState = 0, BookingState = excluded.BookingState, "
    "UpdateTime = CURRENT_TIMESTAMP"
)


def _clean(value):
    return None if value is None else str(value).strip()


class BorrowService:
    def _authorize(self, student_id):
        if not auth_service.is_logged_in():
            return False, ("Authentication required: please log in first. "
                           "Unauthenticated users cannot use circulation functions.")
        if not student_id:
            return False, "Student ID is required."
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        current = auth_service.current_user
        if student_id != current.student_id and not current.admin:
            return False, "You can only perform circulation operations on your own account."
        return True, ""

    def borrow_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, message = self._authorize(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?",
                                 (student_id,))
                if user is None:
                    raise BusinessRuleError("User account not found.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    raise BusinessRuleError(f"Book '{book_id}' does not exist.")
                title = book["BookName"]
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: '{title}' currently has no available copies.")
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (student_id, book_id))
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(
                        "You have already borrowed this book and have not returned it yet.")
                active = fetch_one(conn,
                                   "SELECT COUNT(*) AS c FROM user_book "
                                   "WHERE StudentId = ? AND BorrowState = 1", (student_id,))["c"]
                limit = BORROW_LIMIT_ADMIN if int(user["IsAdmin"] or 0) == 1 else BORROW_LIMIT_USER
                if active >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {limit} books at a time.")
                my_position = int(record["BookingState"] or 0) if record is not None else 0
                reserved_total = int(book["NumBookinged"] or 0)
                ahead = reserved_total if my_position == 0 else my_position - 1
                if int(book["NumCanBorrow"] or 0) <= ahead:
                    raise BusinessRuleError(
                        "The remaining copies are reserved for users ahead of you in the queue.")
                new_reserved = reserved_total
                if my_position > 0:
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?", (book_id, my_position))
                    new_reserved -= 1
                conn.execute(UPSERT_LOAN, (student_id, book_id, today.isoformat()))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (new_reserved, book_id))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("borrow", str(exc))
            return False, DB_FAIL_MESSAGE
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", student_id, f"book={book_id}")
        return True, (f"Borrowed '{title}' successfully. Borrow date: {today.isoformat()}. "
                      f"Due date: {due.isoformat()}.")

    def return_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, message = self._authorize(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (student_id, book_id))
                if record is None or int(record["BorrowState"] or 0) != 1:
                    raise BusinessRuleError("No active borrowing record was found for this book.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    raise BusinessRuleError("Book record not found.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, student_id, book_id))
                new_available = min(int(book["NumCanBorrow"] or 0) + 1, int(book["NumStorage"] or 0))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_available, book_id))
                queue_head = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1",
                    (book_id,))
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("return", str(exc))
            return False, DB_FAIL_MESSAGE
        log_operation("RETURN", student_id, f"book={book_id}")
        message = f"Book '{title}' returned successfully on {today}."
        if queue_head is not None:
            next_user = queue_head["StudentId"]
            log_system_event("RESERVATION_NOTICE",
                             f"book {book_id} is available; notify user {next_user} (queue #1)")
            message += f" The next reader in the queue ({next_user}) has been notified."
        return True, message

    def reserve_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, message = self._authorize(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT 1 AS found FROM user WHERE StudentId = ?",
                             (student_id,)) is None:
                    raise BusinessRuleError("User account not found.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    raise BusinessRuleError(f"Book '{book_id}' does not exist.")
                title = book["BookName"]
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise BusinessRuleError(
                        "Copies are currently available. Please borrow the book directly.")
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (student_id, book_id))
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise BusinessRuleError("You already have this book on loan.")
                if record is not None and int(record["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        "You are already in the reservation queue for this book "
                        f"(queue number {record['BookingState']}).")
                reserved_total = int(book["NumBookinged"] or 0)
                if reserved_total >= int(book["NumStorage"] or 0):
                    raise BusinessRuleError("The reservation queue for this book is full.")
                queue_no = reserved_total + 1
                conn.execute(UPSERT_RESERVATION, (student_id, book_id, today, queue_no))
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (queue_no, book_id))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("reserve", str(exc))
            return False, DB_FAIL_MESSAGE
        log_operation("RESERVE", student_id, f"book={book_id} queue={queue_no}")
        return True, f"Reservation successful for '{title}'. Your queue number is {queue_no}."

    def cancel_reservation(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, message = self._authorize(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (student_id, book_id))
                if record is None or int(record["BookingState"] or 0) <= 0:
                    raise BusinessRuleError("You do not have a reservation for this book.")
                position = int(record["BookingState"])
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BookingState > ?", (book_id, position))
                if record["ReturnTime"] is None and int(record["BorrowState"] or 0) == 0:
                    conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?",
                                 (student_id, book_id))
                else:
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("cancel_reservation", str(exc))
            return False, DB_FAIL_MESSAGE
        log_operation("CANCEL_RESERVATION", student_id, f"book={book_id}")
        return True, "Your reservation has been cancelled."


borrow_service = BorrowService()
