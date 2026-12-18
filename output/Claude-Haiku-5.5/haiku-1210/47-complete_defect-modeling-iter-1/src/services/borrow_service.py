"""Circulation service: borrowing, returning and the reservation queue."""
from datetime import date

from config.settings import MAX_BORROW_LIMIT
from models.circulation import Circulation
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _user_exists(conn, student_id):
    rows = db_manager.query_on(conn, "SELECT 1 AS found FROM user WHERE StudentId = ?", (student_id,))
    return bool(rows)


def _get_book(conn, book_id):
    rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
    return rows[0] if rows else None


def _has_active_loan(conn, student_id, book_id):
    rows = db_manager.query_on(
        conn,
        "SELECT 1 AS found FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
        (student_id, book_id),
    )
    return bool(rows)


def _count_active_loans(conn, student_id):
    rows = db_manager.query_on(
        conn,
        "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
        (student_id,),
    )
    return int(rows[0]["cnt"])


def _get_reservation(conn, student_id, book_id):
    rows = db_manager.query_on(
        conn,
        "SELECT rowid AS rid, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
        (student_id, book_id),
    )
    return rows[0] if rows else None


def _count_pending_reservations(conn, book_id):
    rows = db_manager.query_on(
        conn,
        "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0",
        (book_id,),
    )
    return int(rows[0]["cnt"])


def _remove_reservation_row(conn, rid, book_id, position):
    """Remove a queued reservation and close the gap in the queue numbering."""
    db_manager.update_on(
        conn,
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE rowid = ?",
        (rid,),
    )
    db_manager.update_on(
        conn,
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    db_manager.update_on(
        conn,
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )


def _process_reservation_queue(conn, book_id):
    """Notify the first reader in the queue after a return. Returns their student ID or None."""
    rows = db_manager.query_on(
        conn,
        "SELECT rowid AS rid, StudentId, BookingState FROM user_book "
        "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState LIMIT 1",
        (book_id,),
    )
    if not rows:
        return None
    first = rows[0]
    _remove_reservation_row(conn, first["rid"], book_id, first["BookingState"])
    log_operation("reservation_notify", first["StudentId"], f"book={book_id}; copy available for pickup")
    return first["StudentId"]


class BorrowService:
    """Business rules for loans, returns and reservations."""

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        return validator.validate_book_id(book_id)

    def borrow_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not _user_exists(conn, student_id):
                    return False, "User not found."
                book = _get_book(conn, book_id)
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                if _has_active_loan(conn, student_id, book_id):
                    return False, "You have already borrowed this book. Return it before borrowing again."
                if _count_active_loans(conn, student_id) >= MAX_BORROW_LIMIT:
                    return False, (
                        f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books at a time."
                    )
                available = int(book["NumCanBorrow"])
                if available <= 0:
                    return False, f"'{title}' is out of stock. You can reserve it to join the waiting queue."
                mine = _get_reservation(conn, student_id, book_id)
                ahead = int(mine["BookingState"]) - 1 if mine is not None else _count_pending_reservations(conn, book_id)
                if available <= ahead:
                    return False, f"The available copies of '{title}' are reserved for readers earlier in the queue."
                updated = db_manager.update_on(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (book_id,),
                )
                if updated != 1:
                    return False, "Stock changed while processing. Please try again."
                if mine is not None:
                    _remove_reservation_row(conn, mine["rid"], book_id, mine["BookingState"])
                db_manager.update_on(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, today),
                )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        due = Circulation(student_id, book_id, borrow_time=today, borrow_state=1).due_date
        log_operation("borrow", student_id, f"book={book_id}")
        return True, f"Borrow successful! '{title}' borrowed on {today}. Due date: {due}."

    def return_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.query_on(
                    conn,
                    "SELECT rowid AS rid, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY BorrowTime LIMIT 1",
                    (student_id, book_id),
                )
                if not loans:
                    return False, "No active loan for this book was found under this student ID."
                loan = loans[0]
                book = _get_book(conn, book_id)
                title = book["BookName"] if book else book_id
                db_manager.update_on(
                    conn,
                    "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE rowid = ?",
                    (today, loan["rid"]),
                )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                notified = _process_reservation_queue(conn, book_id)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        overdue = Circulation(student_id, book_id, borrow_time=loan["BorrowTime"], borrow_state=1).is_overdue()
        log_operation("return", student_id, f"book={book_id}; overdue={overdue}")
        message = f"Return successful! '{title}' returned on {today}."
        if overdue:
            message += " Note: this book was returned after the loan period (overdue)."
        if notified:
            message += f" Reservation notice: student {notified} is first in the queue and has been notified."
        return True, message

    def reserve_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                if not _user_exists(conn, student_id):
                    return False, "User not found."
                book = _get_book(conn, book_id)
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                if int(book["NumCanBorrow"]) > 0:
                    return False, f"'{title}' is currently available. Please borrow it instead of reserving."
                if _has_active_loan(conn, student_id, book_id):
                    return False, "You are currently borrowing this book."
                existing = _get_reservation(conn, student_id, book_id)
                if existing is not None:
                    return False, f"You are already in the queue for '{title}' (position {existing['BookingState']})."
                if int(book["NumBookinged"]) >= int(book["NumStorage"]):
                    return False, f"The reservation queue for '{title}' is full."
                top = db_manager.query_on(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS top FROM user_book WHERE BookId = ?",
                    (book_id,),
                )
                queue_no = int(top[0]["top"]) + 1
                db_manager.update_on(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, date.today().isoformat(), queue_no),
                )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("reserve", student_id, f"book={book_id}; queue_no={queue_no}")
        return True, f"Reservation successful! You are number {queue_no} in the queue for '{title}'."

    def cancel_reservation(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                existing = _get_reservation(conn, student_id, book_id)
                if existing is None:
                    return False, "You have no reservation for this book."
                _remove_reservation_row(conn, existing["rid"], book_id, existing["BookingState"])
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("cancel_reservation", student_id, f"book={book_id}")
        return True, "Your reservation has been cancelled."

    # ----- query helpers ----------------------------------------------------
    @staticmethod
    def _loan_query(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return None
        return [Circulation.from_row(row) for row in rows]

    def get_user_circulation(self, student_id):
        """Return current loans, past returns and reservations for a student, or None."""
        student_id = _clean(student_id)
        base = "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND "
        current = self._loan_query(base + "ub.BorrowState = 1 ORDER BY ub.BorrowTime", (student_id,))
        history = self._loan_query(
            base + "ub.BorrowState = 0 AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC",
            (student_id,),
        )
        reservations = self._loan_query(base + "ub.BookingState > 0 ORDER BY ub.BookingState", (student_id,))
        if current is None or history is None or reservations is None:
            return None
        return {"current": current, "history": history, "reservations": reservations}

    def get_active_loans(self):
        return self._loan_query(
            "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        ) or []

    def get_overdue_loans(self):
        return [loan for loan in self.get_active_loans() if loan.is_overdue()]

    def get_reservation_queues(self):
        return self._loan_query(
            "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        ) or []


borrow_service = BorrowService()
