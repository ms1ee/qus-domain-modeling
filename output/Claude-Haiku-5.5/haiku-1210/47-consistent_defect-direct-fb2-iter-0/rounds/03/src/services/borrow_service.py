"""Circulation logic: borrowing, returning, reservations, and loan history."""

import datetime

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS, MAX_COPIES_PER_BOOK
from services.auth_service import auth_service
from services.book_service import compact_reservation_queue
from utils.database import DB_ERRORS, BusinessRuleError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


def _today() -> str:
    return datetime.date.today().isoformat()


def due_date_for(borrow_time: str) -> str:
    """Due date = borrow date + loan period."""
    start = datetime.date.fromisoformat(borrow_time)
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time: str, today: str = None) -> bool:
    """True when today is after the due date of a loan."""
    today = today or _today()
    return datetime.date.fromisoformat(today) > datetime.date.fromisoformat(due_date_for(borrow_time))


class BorrowService:
    """Borrowing, returning, reservation, and history operations."""

    @staticmethod
    def _safe_query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DB_ERRORS:
            return []

    @staticmethod
    def _validate_pair(student_id, book_id):
        sid = clean_text(student_id) or ""
        bid = clean_text(book_id) or ""
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return None, None, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return None, None, error
        return sid, bid, ""

    def borrow_book(self, student_id, book_id) -> tuple:
        """Borrow one copy of a book. Returns (success, message)."""
        sid, bid, error = self._validate_pair(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    raise BusinessRuleError("Authentication failed: student ID is not registered.")
                book = conn.execute(
                    "SELECT BookId, BookName, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if book is None:
                    raise BusinessRuleError("Book ID not found.")
                title = book["BookName"]

                # Duplicate borrowing check comes before the stock check.
                same = conn.execute(
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()["n"]
                if same >= MAX_COPIES_PER_BOOK:
                    raise BusinessRuleError(
                        f"Duplicate borrowing blocked: this book is already borrowed by the current user "
                        f"({same} copies, maximum {MAX_COPIES_PER_BOOK} allowed)."
                    )

                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: '{title}' has no copies available. "
                        "You may reserve it instead."
                    )
                limit = BORROW_LIMITS["admin"] if int(user["IsAdmin"] or 0) else BORROW_LIMITS["user"]
                total = conn.execute(
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ).fetchone()["n"]
                if total >= limit:
                    raise BusinessRuleError(f"Borrowing limit reached: at most {limit} books per account.")

                reservation = conn.execute(
                    "SELECT RecordId, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                required = reservation["BookingState"] if reservation else book["NumBookinged"] + 1
                if book["NumCanBorrow"] < required:
                    raise BusinessRuleError(
                        "All available copies are held for users ahead in the reservation queue. "
                        "Please reserve this book instead."
                    )

                today = _today()
                if reservation:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, reservation["RecordId"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,)
                    )
                    compact_reservation_queue(conn, bid)
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, 1, 0)",
                        (sid, bid, today),
                    )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            log_operation("borrow_rejected", sid, f"book_id={bid} reason={exc}")
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed due to a database error. Please try again."
        log_operation("borrow_book", sid, f"book_id={bid} title={title}")
        return True, (
            f"Borrow successful: '{title}' (ID: {bid}) lent to {sid}. "
            f"Borrow date: {today}, due date: {due_date_for(today)}."
        )

    def return_book(self, student_id, book_id) -> tuple:
        """Return one borrowed copy. Returns (success, message)."""
        sid, bid, error = self._validate_pair(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                today = _today()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                next_user = conn.execute(
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                borrow_time = loan["BorrowTime"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a database error. Please try again."
        log_operation("return_book", sid, f"book_id={bid}")
        message = f"Return successful: book {bid} returned on {today}."
        if is_overdue(borrow_time, today):
            message += f" Note: this book was returned overdue (due {due_date_for(borrow_time)})."
        if next_user is not None:
            message += (
                f" Reservation queue: student {next_user['StudentId']} (queue position "
                f"{next_user['BookingState']}) has been notified that the book is available."
            )
            log_operation("reservation_notify", next_user["StudentId"], f"book_id={bid} available")
        return True, message

    def reserve_book(self, student_id, book_id) -> tuple:
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid, error = self._validate_pair(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("Student ID is not registered.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if book is None:
                    raise BusinessRuleError("Book ID not found.")
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError(
                        "This book is currently available. Please borrow it directly instead of reserving."
                    )
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue (queue number {existing['BookingState']})."
                    )
                if book["NumStorage"] == 0:
                    raise BusinessRuleError("This book has no stock, so it cannot be reserved.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError(
                        "The reservation queue is full (reservations cannot exceed the stock quantity)."
                    )
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, _today(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("reserve_book", sid, f"book_id={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id) -> tuple:
        """Remove a student from a reservation queue. Returns (success, message)."""
        sid, bid, error = self._validate_pair(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if row is None:
                    raise BusinessRuleError("No reservation for this book was found for this student ID.")
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                compact_reservation_queue(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed due to a database error."
        log_operation("cancel_reservation", sid, f"book_id={bid}")
        return True, "Reservation cancelled successfully."

    def get_user_history(self, student_id) -> dict:
        """Return a student's borrowed items, reservations, and returned records."""
        sid = clean_text(student_id) or ""
        rows = self._safe_query(
            "SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.RecordId DESC",
            (sid,),
        )
        result = {"borrowed": [], "reservations": [], "returned": []}
        for row in rows:
            if row["BookingState"] and row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["BorrowState"]:
                row["DueDate"] = due_date_for(row["BorrowTime"])
                row["Overdue"] = is_overdue(row["BorrowTime"])
                result["borrowed"].append(row)
            else:
                result["returned"].append(row)
        return result

    def get_overdue_loans(self) -> list:
        """All active loans past their due date."""
        rows = self._safe_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        overdue = []
        for row in rows:
            if is_overdue(row["BorrowTime"]):
                row["DueDate"] = due_date_for(row["BorrowTime"])
                overdue.append(row)
        return overdue


borrow_service = BorrowService()
