"""Circulation service: borrowing, returning, reserving and personal history."""

from datetime import date, timedelta

from config.settings import LIBRARY_RULES
from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation
from utils.validators import validator, clean_text


def due_info(borrow_text):
    """Return (due_date_text, is_overdue) for a loan that started on borrow_text."""
    try:
        borrowed = date.fromisoformat(str(borrow_text)[:10])
    except ValueError:
        return "-", False
    due = borrowed + timedelta(days=LIBRARY_RULES["loan_period_days"])
    return due.isoformat(), date.today() > due


def _parse_day(text, fallback):
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return fallback


def _actor():
    return auth_service.current_student_id() or "system"


class BorrowService:
    """Implements circulation business rules inside atomic transactions."""

    @staticmethod
    def max_books_for(is_admin):
        if is_admin:
            return LIBRARY_RULES["max_borrow_admin"]
        return LIBRARY_RULES["max_borrow_user"]

    @staticmethod
    def _check_identity(student_id):
        user = auth_service.current_user
        if user is None:
            return False, "Authentication required: please log in before using circulation functions."
        if clean_text(student_id) != user["StudentId"]:
            return False, "Permission denied: you can only manage your own circulation records."
        return True, ""

    # ----- transactional lookups -------------------------------------------
    @staticmethod
    def _load_user(conn, sid):
        rows = db_manager.fetch(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    @staticmethod
    def _load_book(conn, bid):
        rows = db_manager.fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    @staticmethod
    def _load_record(conn, sid, bid):
        rows = db_manager.fetch(
            conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
        )
        return rows[0] if rows else None

    @staticmethod
    def _pending_queue(conn, bid):
        return db_manager.fetch(
            conn,
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState",
            (bid,),
        )

    @staticmethod
    def _count_active_loans(conn, sid):
        rows = db_manager.fetch(
            conn,
            "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (sid,),
        )
        return rows[0]["total"]

    # ----- public operations -----------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, message = self._check_identity(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        today = date.today()
        remaining = 0
        try:
            with db_manager.transaction() as conn:
                user = self._load_user(conn, sid)
                if user is None:
                    return False, "User account not found."
                book = self._load_book(conn, bid)
                if book is None:
                    return False, f"Book ID '{bid}' was not found."
                title = book["BookName"]
                record = self._load_record(conn, sid, bid)
                if record is not None and record["BorrowState"] == 1:
                    return False, (f"You have already borrowed '{title}'. "
                                   f"Duplicate borrowing is not allowed.")
                if book["NumCanBorrow"] <= 0:
                    return False, f"'{title}' is out of stock. You can reserve it to join the queue."
                queue = self._pending_queue(conn, bid)
                consumes_reservation = False
                if queue:
                    if queue[0]["StudentId"] != sid:
                        if record is not None and record["BookingState"] > 0:
                            return False, (f"'{title}' is reserved in queue order. "
                                           f"Your queue number is {record['BookingState']}.")
                        return False, (f"'{title}' is currently reserved by other users. "
                                       f"Please reserve it to join the queue.")
                    consumes_reservation = True
                active = self._count_active_loans(conn, sid)
                limit = self.max_books_for(user["IsAdmin"] == 1)
                if active >= limit:
                    return False, (f"Borrowing limit reached: {active}/{limit} books on loan. "
                                   f"Return a book before borrowing another.")
                today_text = today.isoformat()
                if consumes_reservation:
                    db_manager.write(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today_text, sid, bid),
                    )
                    db_manager.write(
                        conn,
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    db_manager.write(
                        conn,
                        "UPDATE book SET NumBookinged = NumBookinged - 1 "
                        "WHERE BookId = ? AND NumBookinged > 0",
                        (bid,),
                    )
                elif record is not None:
                    db_manager.write(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today_text, sid, bid),
                    )
                else:
                    db_manager.write(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today_text),
                    )
                db_manager.write(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (bid,),
                )
                remaining = book["NumCanBorrow"] - 1
        except DatabaseError as exc:
            return False, str(exc)
        due_text, _ = due_info(today.isoformat())
        log_operation("BOOK_BORROW", sid, f"book_id={bid} due={due_text}")
        return True, (f"Borrow successful! '{title}' is due on {due_text}. "
                      f"Copies still available: {remaining}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, message = self._check_identity(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                record = self._load_record(conn, sid, bid)
                if record is None or record["BorrowState"] != 1:
                    return False, "You do not have an active loan for this book."
                book = self._load_book(conn, bid)
                if book is None:
                    return False, f"Book ID '{bid}' was not found."
                title = book["BookName"]
                borrowed_on = _parse_day(record["BorrowTime"], today)
                db_manager.write(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid),
                )
                db_manager.write(
                    conn,
                    "UPDATE book SET NumCanBorrow = CASE WHEN NumCanBorrow + 1 > NumStorage "
                    "THEN NumStorage ELSE NumCanBorrow + 1 END, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                queue = self._pending_queue(conn, bid)
        except DatabaseError as exc:
            return False, str(exc)
        overdue_days = (today - borrowed_on).days - LIBRARY_RULES["loan_period_days"]
        message = f"Return successful! '{title}' has been returned."
        if overdue_days > 0:
            message += f" It was {overdue_days} day(s) overdue."
        if queue:
            message += (f" Reservation notice: student {queue[0]['StudentId']} is first in the "
                        f"queue and can borrow it now.")
        log_operation("BOOK_RETURN", sid, f"book_id={bid} overdue_days={max(overdue_days, 0)}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, message = self._check_identity(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if self._load_user(conn, sid) is None:
                    return False, "User account not found."
                book = self._load_book(conn, bid)
                if book is None:
                    return False, f"Book ID '{bid}' was not found."
                title = book["BookName"]
                if book["NumCanBorrow"] > 0:
                    return False, f"'{title}' is currently available. Please borrow it directly."
                record = self._load_record(conn, sid, bid)
                if record is not None and record["BorrowState"] == 1:
                    return False, f"You are currently borrowing '{title}'; no reservation is needed."
                if record is not None and record["BookingState"] > 0:
                    return False, (f"You are already in the reservation queue for '{title}' "
                                   f"(queue number {record['BookingState']}).")
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, f"The reservation queue for '{title}' is full."
                position = book["NumBookinged"] + 1
                if record is not None:
                    db_manager.write(
                        conn,
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
                else:
                    db_manager.write(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                db_manager.write(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_RESERVE", sid, f"book_id={bid} queue_no={position}")
        return True, f"Reservation successful! You are number {position} in the queue for '{title}'."

    def cancel_reservation(self, student_id, book_id, enforce_identity=True):
        """Cancel a reservation and close the gap in the queue. Returns (success, message).

        enforce_identity=False is used by administrators from the circulation menu.
        """
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if enforce_identity:
            ok, message = self._check_identity(sid)
            if not ok:
                return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                record = self._load_record(conn, sid, bid)
                if record is None or record["BookingState"] <= 0:
                    return False, "No active reservation was found for this book."
                book = self._load_book(conn, bid)
                title = book["BookName"] if book else bid
                position = record["BookingState"]
                if record["ReturnTime"] is None:
                    # Fresh reservation without any previous loan: remove the row.
                    db_manager.write(
                        conn, "DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                    )
                else:
                    db_manager.write(
                        conn,
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (sid, bid),
                    )
                db_manager.write(
                    conn,
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BookingState > ?",
                    (bid, position),
                )
                db_manager.write(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged - 1 "
                    "WHERE BookId = ? AND NumBookinged > 0",
                    (bid,),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_RESERVE_CANCEL", sid, f"book_id={bid} queue_no={position}")
        return True, f"Reservation for '{title}' has been cancelled."

    def get_user_history(self, student_id):
        """Return {'borrowed', 'reserved', 'returned'} lists, or None on failure."""
        sid = clean_text(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, b.Auth, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, b.BookName",
                (sid,),
            )
        except DatabaseError:
            return None
        history = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            if row["BorrowState"] == 1:
                due, overdue = due_info(row["BorrowTime"])
                history["borrowed"].append({**row, "due_date": due, "overdue": overdue})
            elif row["BookingState"] > 0:
                history["reserved"].append(dict(row))
            elif row["ReturnTime"] is not None:
                history["returned"].append(dict(row))
        return history


borrow_service = BorrowService()
