"""Circulation service: borrowing, returning, reserving and circulation queries."""
from datetime import date, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _today():
    return date.today().isoformat()


def _text(value):
    return "" if value is None else str(value).strip()


def cancel_reservation_in_tx(conn, student_id, book_id):
    """Remove a reservation inside an open transaction and renumber the queue.

    Returns True if a reservation was removed, False if none existed."""
    record = db_manager.tx_fetchone(
        conn, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
    if record is None or not record["BookingState"]:
        return False
    position = record["BookingState"]
    db_manager.tx_exec(
        conn, "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
              "WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
    db_manager.tx_exec(
        conn, "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
              "WHERE BookId = ? AND BookingState > ?", (book_id, position))
    db_manager.tx_exec(
        conn, "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
              "WHERE BookId = ?", (book_id,))
    return True


def _decorate(row):
    """Add DueDate and a human-readable Status to a user_book row."""
    item = dict(row)
    item.setdefault("DueDate", None)
    if item.get("BorrowState") == 1:
        try:
            due = date.fromisoformat(str(item["BorrowTime"])) + timedelta(days=LOAN_PERIOD_DAYS)
        except ValueError:
            due = None
        item["DueDate"] = due.isoformat() if due else None
        overdue = due is not None and date.today() > due
        item["Status"] = "Overdue" if overdue else "Borrowed"
    elif (item.get("BookingState") or 0) > 0:
        item["Status"] = f"Reserved (queue {item['BookingState']})"
    else:
        item["Status"] = "Returned"
    return item


class BorrowService:
    """Implements the circulation business rules."""

    @staticmethod
    def get_borrow_limit(is_admin):
        return BORROW_LIMIT_ADMIN if is_admin else BORROW_LIMIT_USER

    @staticmethod
    def _fetch_record(conn, student_id, book_id):
        return db_manager.tx_fetchone(
            conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))

    @staticmethod
    def _validate_ids(student_id, book_id):
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        return validator.validate_book_id(book_id)

    @staticmethod
    def _check_identity(student_id):
        """Identity verification: a session must exist, and regular users may only act for themselves."""
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in before borrowing books."
        if current.get("IsAdmin") != 1 and current.get("StudentId") != student_id:
            return False, "Identity check failed: you can only borrow books under your own student ID."
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        sid, bid = _text(student_id), _text(book_id)
        valid, error = self._check_identity(sid)
        if not valid:
            return False, error
        valid, error = self._validate_ids(sid, bid)
        if not valid:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = db_manager.tx_fetchone(
                    conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessRuleError("Identity check failed: this student ID is not registered.")
                book = db_manager.tx_fetchone(
                    conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                record = self._fetch_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    raise BusinessRuleError("Duplicate borrowing: you already have this book on loan.")
                limit = self.get_borrow_limit(user["IsAdmin"] == 1)
                active = db_manager.tx_fetchone(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if active["cnt"] >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: at most {limit} books can be on loan at the same time.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        "Insufficient stock: no copies are currently available. You may reserve this book instead.")
                if record and record["BookingState"] > 0:
                    cancel_reservation_in_tx(conn, sid, bid)
                db_manager.tx_exec(
                    conn, "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE BookId = ?", (bid,))
                if record:
                    db_manager.tx_exec(
                        conn, "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                              "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                              "WHERE StudentId = ? AND BookId = ?", (_today(), sid, bid))
                else:
                    db_manager.tx_exec(
                        conn, "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                              "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, _today()))
                name = book["BookName"]
                due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BORROW", sid, f"book_id={bid}")
        return True, f"Borrow successful! '{name}' is on loan to you. Please return it by {due}."

    def return_book(self, student_id, book_id):
        """Return a borrowed book, restock it and notify the next reserver. Returns (success, message)."""
        sid, bid = _text(student_id), _text(book_id)
        valid, error = self._validate_ids(sid, bid)
        if not valid:
            return False, error
        next_user = None
        try:
            with db_manager.transaction() as conn:
                book = db_manager.tx_fetchone(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError("Book not found.")
                record = self._fetch_record(conn, sid, bid)
                if record is None or record["BorrowState"] != 1:
                    raise BusinessRuleError("This book is not currently on loan to the given student ID.")
                db_manager.tx_exec(
                    conn, "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                          "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (_today(), sid, bid))
                db_manager.tx_exec(
                    conn, "UPDATE book SET NumCanBorrow = CASE WHEN NumCanBorrow + 1 > NumStorage "
                          "THEN NumStorage ELSE NumCanBorrow + 1 END, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE BookId = ?", (bid,))
                next_user = db_manager.tx_fetchone(
                    conn, "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                          "ORDER BY BookingState LIMIT 1", (bid,))
                name = book["BookName"]
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        message = f"Return successful! '{name}' has been returned and restocked."
        log_operation("RETURN", sid, f"book_id={bid}")
        if next_user is not None:
            notified = next_user["StudentId"]
            log_operation("NOTIFY", notified, f"reserved book_id={bid} is available")
            message += f" Reservation notice: student {notified} is first in the queue and has been notified."
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid = _text(student_id), _text(book_id)
        valid, error = self._validate_ids(sid, bid)
        if not valid:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = db_manager.tx_fetchone(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessRuleError("Identity check failed: this student ID is not registered.")
                book = db_manager.tx_fetchone(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                record = self._fetch_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    raise BusinessRuleError("You already have this book on loan; no reservation is needed.")
                if record and record["BookingState"] > 0:
                    raise BusinessRuleError(
                        f"You already hold queue number {record['BookingState']} for this book.")
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError(
                        "Copies are available now. Please borrow the book directly instead of reserving it.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError("The reservation queue is full for this book.")
                queue_number = book["NumBookinged"] + 1
                if record:
                    db_manager.tx_exec(
                        conn, "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                              "WHERE StudentId = ? AND BookId = ?", (queue_number, sid, bid))
                else:
                    db_manager.tx_exec(
                        conn, "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                              "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, _today(), queue_number))
                db_manager.tx_exec(
                    conn, "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE BookId = ?", (bid,))
                name = book["BookName"]
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"book_id={bid} queue={queue_number}")
        return True, f"Reservation successful for '{name}'. Your queue number is {queue_number}."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation. Returns (success, message)."""
        sid, bid = _text(student_id), _text(book_id)
        valid, error = self._validate_ids(sid, bid)
        if not valid:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if not cancel_reservation_in_tx(conn, sid, bid):
                    raise BusinessRuleError("No reservation was found for this book.")
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("CANCEL_RESERVATION", sid, f"book_id={bid}")
        return True, "Reservation cancelled. The queue has been updated."

    def get_user_loans(self, student_id):
        """Currently borrowed books of a user, with due dates and overdue status."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (_text(student_id),))
        except DatabaseError:
            return []
        return [_decorate(row) for row in rows]

    def get_user_history(self, student_id):
        """All circulation records of a user (loans, reservations and past returns)."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
                (_text(student_id),))
        except DatabaseError:
            return []
        return [_decorate(row) for row in rows]

    def get_all_active_loans(self):
        """All currently borrowed books in the library, with overdue status."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId")
        except DatabaseError:
            return []
        return [_decorate(row) for row in rows]


borrow_service = BorrowService()
