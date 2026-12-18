"""Circulation service: borrowing, returning, reserving and circulation queries."""
import datetime

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT, MAX_RESERVATIONS_PER_BOOK
from models.circulation import CirculationRecord
from services.book_service import book_service
from services.context import current_actor
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

_RECORD_SELECT = (
    "SELECT ub.RecordId, ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
    "ub.BookingState, ub.CreateTime, ub.UpdateTime, b.BookName AS BookName "
    "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId"
)


def today_str():
    return datetime.date.today().isoformat()


def calculate_due_date(borrow_time):
    """Return the due date (borrow date + loan period) as a date object."""
    return datetime.date.fromisoformat(str(borrow_time)[:10]) + datetime.timedelta(days=LOAN_PERIOD_DAYS)


def is_overdue(record):
    """True when an active loan has passed its due date."""
    if not record.borrow_state:
        return False
    try:
        return calculate_due_date(record.borrow_time) < datetime.date.today()
    except ValueError:
        return False


class BorrowService:
    """Business logic for circulation. Permission checks are made by the menus."""

    def _validate_ids(self, student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        return True, ""

    def borrow_book(self, student_id, book_id):
        ok, error = self._validate_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        borrow_date = today_str()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "User account not found."
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                if int(book["NumCanBorrow"]) <= 0:
                    return False, f"Insufficient stock for '{title}'. You can reserve it instead."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if active >= MAX_BORROW_LIMIT:
                    return False, f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books at a time."
                duplicate = conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                ).fetchone()
                if duplicate is not None:
                    return False, f"You already have '{title}' on loan."
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, borrow_date),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        due = calculate_due_date(borrow_date).isoformat()
        log_operation("BORROW", sid, f"Borrowed book {bid}")
        return True, f"Borrowed '{title}' successfully. Borrow date: {borrow_date}, due date: {due}."

    def return_book(self, student_id, book_id):
        ok, error = self._validate_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        return_date = today_str()
        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    return False, "No active loan of this book was found for this student ID."
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (return_date, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                notified = None
                next_reservation = conn.execute(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                ).fetchone()
                if next_reservation is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (next_reservation["RecordId"],),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?",
                        (bid,),
                    )
                    notified = next_reservation["StudentId"]
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("RETURN", sid, f"Returned book {bid}")
        message = f"Returned '{title}' successfully on {return_date}. Stock has been updated."
        if notified is not None:
            log_operation("RESERVATION_NOTIFY", notified, f"Book {bid} is available for the reservation queue")
            message += f" Reservation queue: student {notified} has been notified that the book is available."
        return True, message

    def reserve_book(self, student_id, book_id):
        """Reserve an out-of-stock book. Returns (success, message, queue_number or None)."""
        ok, error = self._validate_ids(student_id, book_id)
        if not ok:
            return False, error, None
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        reserve_date = today_str()
        queue_no = None
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "User account not found.", None
                book = conn.execute("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, f"No book found with ID '{bid}'.", None
                title = book["BookName"]
                if int(book["NumCanBorrow"]) > 0:
                    return False, f"'{title}' is currently in stock. Please borrow it directly.", None
                existing = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid, bid),
                ).fetchone()["c"]
                if existing:
                    return False, "You already have an active loan or reservation for this book.", None
                queued = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                ).fetchone()["c"]
                if queued >= MAX_RESERVATIONS_PER_BOOK:
                    return False, "The reservation queue for this book is full. Please try again later.", None
                queue_no = queued + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, reserve_date, queue_no),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again.", None
        log_operation("RESERVE", sid, f"Reserved book {bid} at queue {queue_no}")
        return True, f"Reservation successful for '{title}'. Your queue number is {queue_no}.", queue_no

    def cancel_reservation(self, student_id, book_id):
        ok, error = self._validate_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                reservation = conn.execute(
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if reservation is None:
                    return False, "No active reservation was found for this book."
                position = int(reservation["BookingState"])
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ?",
                    (bid, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("CANCEL_RESERVATION", sid, f"Cancelled reservation for book {bid}")
        return True, "Your reservation has been cancelled. Queue positions were updated."

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for one user."""
        empty = {"borrowed": [], "reserved": [], "history": []}
        sid = str(student_id or "").strip()
        try:
            rows = db_manager.execute_query(
                _RECORD_SELECT + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.RecordId DESC", (sid,)
            )
        except DatabaseError:
            return empty
        records = [CirculationRecord.from_row(row) for row in rows]
        return {
            "borrowed": [r for r in records if r.borrow_state],
            "reserved": [r for r in records if not r.borrow_state and r.booking_state > 0],
            "history": [r for r in records if not r.borrow_state and r.booking_state == 0 and r.return_time],
        }

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(_RECORD_SELECT + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        except DatabaseError:
            return []
        return [CirculationRecord.from_row(row) for row in rows]

    def get_overdue_loans(self):
        return [record for record in self.get_all_active_loans() if is_overdue(record)]

    def get_reservation_queue(self, book_id):
        bid = str(book_id or "").strip()
        try:
            rows = db_manager.execute_query(
                _RECORD_SELECT + " WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
                "ORDER BY ub.BookingState",
                (bid,),
            )
        except DatabaseError:
            return []
        return [CirculationRecord.from_row(row) for row in rows]

    def get_book_circulation_status(self, book_id):
        """Return {'book', 'active_loans', 'queue'} for a book, or None when it does not exist."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                _RECORD_SELECT + " WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (book.book_id,)
            )
        except DatabaseError as exc:
            log_error("book_status", str(exc))
            rows = []
        return {
            "book": book,
            "active_loans": [CirculationRecord.from_row(row) for row in rows],
            "queue": self.get_reservation_queue(book.book_id),
        }


borrow_service = BorrowService()
