"""Circulation workflows: borrowing, returning, reservations and loan queries.

Every state-changing operation runs inside a single database transaction so that
the book inventory and the circulation records stay consistent.
"""
from datetime import date, timedelta
from typing import Optional

from config import settings
from models.entities import CirculationRecord, Reservation
from services.service_errors import BusinessRuleError
from utils.database import db_manager, DatabaseError
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator, first_error


def today_str() -> str:
    return date.today().isoformat()


def due_date_of(borrow_time: str) -> str:
    return (date.fromisoformat(str(borrow_time)[:10]) + timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time) -> bool:
    if not borrow_time:
        return False
    try:
        due = date.fromisoformat(str(borrow_time)[:10]) + timedelta(days=settings.LOAN_PERIOD_DAYS)
    except ValueError:
        return False
    return date.today() > due


def _clean(value) -> Optional[str]:
    return None if value is None else str(value).strip()


def _scalar(conn, sql, params=()):
    return conn.execute(sql, tuple(params)).fetchone()[0]


class BorrowService:
    """Borrow, return and reserve books. Permission checks are performed by the menus."""

    def __init__(self, db=None):
        self._db = db or db_manager

    @staticmethod
    def _validate_ids(student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        error = first_error(validator.validate_student_id(sid), validator.validate_book_id(bid))
        return sid, bid, error

    @staticmethod
    def _own_reservation(conn, sid, bid):
        return conn.execute(
            "SELECT rowid AS rid, BookingState FROM user_book "
            "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
            (sid, bid),
        ).fetchone()

    @staticmethod
    def _renumber_queue(conn, bid):
        """Keep reservation queue positions contiguous (1..n) after a change."""
        rows = conn.execute(
            "SELECT rowid AS rid FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
            "ORDER BY BookingState, rowid",
            (bid,),
        ).fetchall()
        for position, row in enumerate(rows, start=1):
            conn.execute("UPDATE user_book SET BookingState = ? WHERE rowid = ?", (position, row["rid"]))

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Checks stock, the reservation queue and the loan limit. Returns (success, message)."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with self._db.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("Student ID not found. Please register first.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                duplicate = _scalar(
                    conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if duplicate:
                    raise BusinessRuleError("You already have this book on loan.")
                active = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if active >= settings.BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached ({settings.BORROW_LIMIT} books). Return a book before borrowing again."
                    )
                own = self._own_reservation(conn, sid, bid)
                available = book["NumCanBorrow"]
                if available < 1:
                    raise BusinessRuleError("This book is out of stock. You can place a reservation in the queue.")
                required = own["BookingState"] if own else book["NumBookinged"] + 1
                if available < required:
                    raise BusinessRuleError(
                        "Available copies are reserved for users ahead of you in the queue. Please reserve the book instead."
                    )
                if own:
                    conn.execute("DELETE FROM user_book WHERE rowid = ?", (own["rid"],))
                    conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                    self._renumber_queue(conn, bid)
                borrow_day = today_str()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, borrow_day),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
                remaining = settings.BORROW_LIMIT - active - 1
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("BORROW", sid, f"book={bid}")
        return True, (
            f"Borrowing successful! '{title}' is due on {due_date_of(borrow_day)}. "
            f"Remaining borrow quota: {remaining}."
        )

    def return_book(self, student_id, book_id):
        """Return a borrowed book, restore stock and report the next reservation. Returns (success, message)."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with self._db.transaction() as conn:
                loan = conn.execute(
                    "SELECT u.rowid AS rid, u.BorrowTime AS BorrowTime, b.BookName AS BookName "
                    "FROM user_book u JOIN book b ON b.BookId = u.BookId "
                    "WHERE u.StudentId = ? AND u.BookId = ? AND u.BorrowState = 1 LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                return_day = today_str()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE rowid = ?",
                    (return_day, loan["rid"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_user = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                late = is_overdue(loan["BorrowTime"])
                title = loan["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("return_book", str(exc))
            return False, "Return failed because of a database error. Please try again."
        log_operation("RETURN", sid, f"book={bid}")
        message = f"'{title}' returned successfully on {return_day}."
        if late:
            message += " Note: this loan was overdue."
        if next_user is not None:
            message += f" Reservation notice: student {next_user['StudentId']} is next in the queue."
            log_system_event("RESERVATION_NOTICE", f"book={bid} next_student={next_user['StudentId']}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with self._db.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("Student ID not found. Please register first.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError("Copies are currently available. Please borrow the book instead of reserving it.")
                if _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                           (sid, bid)):
                    raise BusinessRuleError("You already have this book on loan.")
                existing = self._own_reservation(conn, sid, bid)
                if existing is not None:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue for this book (queue number {existing['BookingState']})."
                    )
                on_loan = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
                capacity = book["NumStorage"] + on_loan
                if book["NumBookinged"] >= capacity:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today_str(), position),
                )
                conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Remove a reservation and close the gap in the queue. Returns (success, message)."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with self._db.transaction() as conn:
                own = self._own_reservation(conn, sid, bid)
                if own is None:
                    raise BusinessRuleError("No reservation for this book was found for your account.")
                conn.execute("DELETE FROM user_book WHERE rowid = ?", (own["rid"],))
                conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                self._renumber_queue(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed because of a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, f"Reservation for book {bid} has been cancelled."

    def get_user_records(self, student_id):
        """Current loans, reservations and past returns for a user. Returns None on database errors."""
        sid = _clean(student_id)
        try:
            rows = self._db.execute_query(
                "SELECT u.*, b.BookName AS BookName FROM user_book u JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? ORDER BY u.rowid DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        records = [CirculationRecord.from_row(row) for row in rows]
        return {
            "borrowed": [r for r in records if r.borrowState],
            "reservations": [r for r in records if not r.borrowState and r.bookingState > 0],
            "history": [r for r in records if not r.borrowState and r.bookingState == 0],
        }

    def get_all_active_loans(self) -> list:
        try:
            rows = self._db.execute_query(
                "SELECT u.*, b.BookName AS BookName FROM user_book u JOIN book b ON b.BookId = u.BookId "
                "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.rowid"
            )
        except DatabaseError:
            return []
        return [CirculationRecord.from_row(row) for row in rows]

    def get_reservations_for_book(self, book_id) -> list:
        bid = _clean(book_id)
        try:
            rows = self._db.execute_query(
                "SELECT StudentId, BookId, BookingState, CreateTime FROM user_book "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState",
                (bid,),
            )
        except DatabaseError:
            return []
        return [
            Reservation(
                queuePosition=int(row["BookingState"]),
                reservationTime=row["CreateTime"],
                studentId=row["StudentId"],
                bookId=row["BookId"],
            )
            for row in rows
        ]


borrow_service = BorrowService()
