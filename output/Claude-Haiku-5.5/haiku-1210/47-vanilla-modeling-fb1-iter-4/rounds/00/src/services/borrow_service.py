"""Circulation service: borrowing, returning, reserving and circulation queries."""
import datetime

from config.settings import LOAN_LIMITS, LOAN_PERIOD_DAYS
from models.circulation import CirculationRecord
from services.auth_service import auth_service
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator


def _today():
    return datetime.date.today().isoformat()


class BorrowService:
    """Business rules for borrow, return and reservation operations."""

    @staticmethod
    def _check_login(student_id):
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required. Please log in first."
        if student_id != current.student_id:
            return False, "Access denied: you can only manage your own circulation records."
        return True, ""

    @staticmethod
    def _normalise(value):
        return "" if value is None else str(value).strip()

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        student_id = self._normalise(student_id)
        book_id = self._normalise(book_id)
        ok, message = self._check_login(student_id)
        if not ok:
            log_operation("BORROW_DENIED", student_id or "-", message)
            return False, message
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error

        try:
            with db_manager.transaction() as conn:
                ok, message = self._borrow_in_tx(conn, student_id, book_id)
        except DB_ERRORS as exc:
            log_error("BORROW", str(exc))
            return False, "Borrowing failed because of a database error. Please try again."
        if ok:
            log_operation("BOOK_BORROW", student_id, f"book_id={book_id}")
        return ok, message

    def _borrow_in_tx(self, conn, student_id, book_id):
        user_row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,)).fetchone()
        if user_row is None:
            return False, "User account not found."
        limit = LOAN_LIMITS["admin"] if int(user_row["IsAdmin"] or 0) == 1 else LOAN_LIMITS["user"]

        book = conn.execute(
            "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (book_id,)
        ).fetchone()
        if book is None:
            return False, f"Book ID '{book_id}' does not exist."
        name = book["BookName"]
        available = int(book["NumCanBorrow"] or 0)
        if available <= 0:
            return False, (
                f"Insufficient stock: '{name}' has no available copies. "
                f"You can place a reservation instead."
            )

        existing = conn.execute(
            "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        ).fetchone()
        if existing is not None and int(existing["BorrowState"] or 0) == 1:
            return False, f"You have already borrowed '{name}'. Duplicate borrowing is not allowed."

        active = conn.execute(
            "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,),
        ).fetchone()["n"]
        if active >= limit:
            return False, f"Borrowing limit reached: you may hold at most {limit} books. Return a book first."

        today = _today()
        if existing is not None and int(existing["BookingState"] or 0) > 0:
            self._release_reservation_slot(conn, book_id, int(existing["BookingState"]))

        if existing is None:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState, "
                "CreateTime, UpdateTime) VALUES (?, ?, ?, NULL, 1, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (student_id, book_id, today),
            )
        else:
            conn.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, student_id, book_id),
            )
        conn.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        due = (datetime.date.today() + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return True, (
            f"Borrowing successful! '{name}' was borrowed on {today} and is due on {due}. "
            f"Copies still available: {available - 1}."
        )

    @staticmethod
    def _release_reservation_slot(conn, book_id, position):
        conn.execute(
            "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
            "WHERE BookId = ?",
            (book_id,),
        )
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
            (book_id, position),
        )

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        student_id = self._normalise(student_id)
        book_id = self._normalise(book_id)
        ok, message = self._check_login(student_id)
        if not ok:
            return False, message
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error

        try:
            with db_manager.transaction() as conn:
                ok, message = self._return_in_tx(conn, student_id, book_id)
        except DB_ERRORS as exc:
            log_error("RETURN", str(exc))
            return False, "Return failed because of a database error. Please try again."
        if ok:
            log_operation("BOOK_RETURN", student_id, f"book_id={book_id}")
        return ok, message

    def _return_in_tx(self, conn, student_id, book_id):
        book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()
        if book is None:
            return False, f"Book ID '{book_id}' does not exist."
        name = book["BookName"]
        record = conn.execute(
            "SELECT BorrowState FROM user_book WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        ).fetchone()
        if record is None or int(record["BorrowState"] or 0) != 1:
            return False, f"You have not borrowed '{name}', so it cannot be returned."

        today = _today()
        conn.execute(
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (today, student_id, book_id),
        )
        conn.execute(
            "UPDATE book SET NumCanBorrow = CASE WHEN NumCanBorrow < NumStorage "
            "THEN NumCanBorrow + 1 ELSE NumStorage END, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        message = f"Return successful! '{name}' was returned on {today}."
        head = conn.execute(
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState LIMIT 1",
            (book_id,),
        ).fetchone()
        if head is not None:
            message += f" Reservation notice: student {head['StudentId']} is first in the queue and has been notified."
            log_system_event("RESERVATION_NOTICE", f"book_id={book_id} notified={head['StudentId']}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        student_id = self._normalise(student_id)
        book_id = self._normalise(book_id)
        ok, message = self._check_login(student_id)
        if not ok:
            return False, message
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error

        try:
            with db_manager.transaction() as conn:
                ok, message = self._reserve_in_tx(conn, student_id, book_id)
        except DB_ERRORS as exc:
            log_error("RESERVE", str(exc))
            return False, "Reservation failed because of a database error. Please try again."
        if ok:
            log_operation("BOOK_RESERVE", student_id, f"book_id={book_id}")
        return ok, message

    def _reserve_in_tx(self, conn, student_id, book_id):
        user = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone()
        if user is None:
            return False, "User account not found."
        book = conn.execute(
            "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
            (book_id,),
        ).fetchone()
        if book is None:
            return False, f"Book ID '{book_id}' does not exist."
        name = book["BookName"]
        if int(book["NumCanBorrow"] or 0) > 0:
            return False, f"'{name}' has available copies. Please borrow it directly instead of reserving."

        existing = conn.execute(
            "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        ).fetchone()
        if existing is not None and int(existing["BorrowState"] or 0) == 1:
            return False, f"You have already borrowed '{name}'."
        if existing is not None and int(existing["BookingState"] or 0) > 0:
            return False, (
                f"You are already in the reservation queue for '{name}' "
                f"(queue number {existing['BookingState']})."
            )
        booked = int(book["NumBookinged"] or 0)
        if booked >= int(book["NumStorage"] or 0):
            return False, f"The reservation queue for '{name}' is full (reservations cannot exceed stock)."

        position = booked + 1
        today = _today()
        conn.execute(
            "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (position, book_id),
        )
        if existing is None:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState, "
                "CreateTime, UpdateTime) VALUES (?, ?, ?, NULL, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (student_id, book_id, today, position),
            )
        else:
            conn.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, BookingState = ?, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, position, student_id, book_id),
            )
        return True, f"Reservation successful for '{name}'. Your queue number is {position}."

    def get_user_records(self, student_id):
        """Return a user's records grouped as borrowed, reserved and returned."""
        result = {"borrowed": [], "reserved": [], "returned": []}
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState, ub.CreateTime, ub.UpdateTime "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
                (self._normalise(student_id),),
            )
        except DB_ERRORS:
            return result
        for row in rows:
            record = CirculationRecord.from_row(row)
            if record.borrow_state:
                result["borrowed"].append(record)
            elif record.booking_state > 0:
                result["reserved"].append(record)
            elif record.return_time:
                result["returned"].append(record)
        return result

    def get_all_active_loans(self):
        """All current loans with borrower and book information (list of dicts)."""
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, u.Name AS UserName, ub.BookId, b.BookName, ub.BorrowTime "
                "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.BookId"
            )
        except DB_ERRORS:
            return []

    def get_all_reservations(self):
        """All reservation queue entries ordered by book and queue position (list of dicts)."""
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.StudentId, u.Name AS UserName, ub.BookingState "
                "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DB_ERRORS:
            return []


borrow_service = BorrowService()
