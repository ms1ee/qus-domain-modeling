"""Circulation services: borrowing, returning, reserving and querying loans."""

from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMIT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DB_ERRORS, BusinessRuleError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

_CIRCULATION_SELECT = (
    "SELECT ub.id, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
    "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
)


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _decorate_loans(rows):
    """Add DueDate and Status (OVERDUE / On loan) to active loan rows."""
    today = date.today()
    for row in rows:
        borrow_day = _parse_date(row.get("BorrowTime"))
        due = borrow_day + timedelta(days=LOAN_PERIOD_DAYS) if borrow_day else None
        overdue = bool(due and today > due and not row.get("ReturnTime"))
        row["DueDate"] = due.isoformat() if due else "-"
        row["Status"] = "OVERDUE" if overdue else "On loan"
    return rows


def _remove_reservation(conn, row_id, book_id, queue_position):
    """Delete a reservation and shift the queue positions behind it."""
    conn.execute("DELETE FROM user_book WHERE id = ?", (row_id,))
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, queue_position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    @staticmethod
    def _normalize(student_id, book_id):
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            raise BusinessRuleError(message)
        ok, message = validator.validate_book_id(bid)
        if not ok:
            raise BusinessRuleError(message)
        return sid, bid

    @staticmethod
    def _check_session(sid):
        """Authentication check: a user must be logged in and may only act on their own account.

        Administrators may act on behalf of any user.
        """
        user = auth_service.current_user
        if user is None:
            raise BusinessRuleError("Authentication required. Please log in first.")
        if not user.is_administrator and user.student_id != sid:
            raise BusinessRuleError("You can only perform circulation operations on your own account.")

    @staticmethod
    def _require_user(conn, sid):
        row = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
        if row is None:
            raise BusinessRuleError("Student ID not found. Please check the ID.")

    @staticmethod
    def _require_book(conn, bid):
        row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
        if row is None:
            raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
        return row

    @staticmethod
    def _active_loan(conn, sid, bid):
        return conn.execute(
            "SELECT id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
            "ORDER BY id LIMIT 1",
            (sid, bid),
        ).fetchone()

    @staticmethod
    def _own_reservation(conn, sid, bid):
        return conn.execute(
            "SELECT id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0",
            (sid, bid),
        ).fetchone()

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            self._check_session(sid)
            with db_manager.transaction() as conn:
                self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["total"]
                if active >= BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {BORROW_LIMIT} books. Return one first."
                    )
                if self._active_loan(conn, sid, bid) is not None:
                    raise BusinessRuleError("You already have a copy of this book on loan.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        "Insufficient stock: no copies are available. You can reserve the book instead."
                    )
                reservation = self._own_reservation(conn, sid, bid)
                if reservation is None and book["NumCanBorrow"] <= book["NumBookinged"]:
                    raise BusinessRuleError(
                        "All available copies are held for users in the reservation queue. "
                        "Please reserve the book instead."
                    )
                if reservation is not None:
                    _remove_reservation(conn, reservation["id"], bid, reservation["BookingState"])
                today = date.today().isoformat()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
            due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
            log_operation("borrow", sid, f"book={bid}")
            return True, f"Borrow successful! '{book['BookName']}' (ID: {bid}). Due date: {due}."
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed because of a database error. Please try again."

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            self._check_session(sid)
            today = date.today()
            with db_manager.transaction() as conn:
                loan = self._active_loan(conn, sid, bid)
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for this student.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                    (today.isoformat(), loan["id"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                head = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
            notice = ""
            borrow_day = _parse_date(loan["BorrowTime"])
            if borrow_day and (today - borrow_day).days > LOAN_PERIOD_DAYS:
                notice += " Note: this book was returned after the loan period (overdue)."
            if head is not None:
                notice += (
                    f" Reservation queue: the next user ({head['StudentId']}) "
                    "has been notified that the book is available."
                )
                log_operation("reservation_notify", head["StudentId"], f"book={bid} available")
            log_operation("return", sid, f"book={bid}")
            return True, (
                f"Return successful! '{book['BookName']}' (ID: {bid}) returned on {today.isoformat()}.{notice}"
            )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("return_book", str(exc))
            return False, "Return failed because of a database error. Please try again."

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message incl. queue position)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            self._check_session(sid)
            with db_manager.transaction() as conn:
                self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                if self._active_loan(conn, sid, bid) is not None:
                    raise BusinessRuleError("You already have this book on loan.")
                existing = self._own_reservation(conn, sid, bid)
                if existing is not None:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue (position {existing['BookingState']})."
                    )
                if book["NumCanBorrow"] > book["NumBookinged"]:
                    raise BusinessRuleError("Copies are available now. Please borrow the book directly.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError("The reservation queue is full for this book.")
                position = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS position FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                ).fetchone()["position"]
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, date.today().isoformat(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
            log_operation("reserve", sid, f"book={bid} queue={position}")
            return True, (
                f"Reservation successful! '{book['BookName']}' (ID: {bid}). Your queue number is {position}."
            )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed because of a database error. Please try again."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a pending reservation. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            self._check_session(sid)
            with db_manager.transaction() as conn:
                reservation = self._own_reservation(conn, sid, bid)
                if reservation is None:
                    raise BusinessRuleError("No reservation for this book was found for this student.")
                _remove_reservation(conn, reservation["id"], bid, reservation["BookingState"])
            log_operation("cancel_reservation", sid, f"book={bid}")
            return True, "Reservation cancelled. The queue has been updated."
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed because of a database error."

    def get_active_loans(self, student_id):
        rows = db_manager.execute_query(
            _CIRCULATION_SELECT + "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (clean_text(student_id),),
        )
        return _decorate_loans(rows)

    def get_loan_history(self, student_id):
        """Returned books (past records)."""
        return db_manager.execute_query(
            _CIRCULATION_SELECT
            + "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
            + "ORDER BY ub.BorrowTime DESC",
            (clean_text(student_id),),
        )

    def get_reservations(self, student_id):
        return db_manager.execute_query(
            _CIRCULATION_SELECT
            + "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (clean_text(student_id),),
        )

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            _CIRCULATION_SELECT + "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id"
        )
        return _decorate_loans(rows)

    def get_book_loans(self, book_id):
        rows = db_manager.execute_query(
            _CIRCULATION_SELECT + "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (clean_text(book_id),),
        )
        return _decorate_loans(rows)

    def get_book_queue(self, book_id):
        return db_manager.execute_query(
            _CIRCULATION_SELECT
            + "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (clean_text(book_id),),
        )


borrow_service = BorrowService()
