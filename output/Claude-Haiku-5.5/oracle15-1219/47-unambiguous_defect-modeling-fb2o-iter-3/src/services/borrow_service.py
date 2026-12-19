"""Circulation service: borrowing, returning, reserving and circulation queries."""

from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from models.user import User
from services.auth_service import auth_service
from services.book_service import cancel_reservation_tx
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def borrow_limit_for(user: User) -> int:
    """Maximum number of simultaneous loans allowed for the user's role."""
    return MAX_BORROW_ADMIN if user.is_administrator else MAX_BORROW_USER


def due_date_for(borrow_time) -> Optional[date]:
    """Due date = borrow date + loan period. Returns None for malformed dates."""
    try:
        return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
    except (TypeError, ValueError):
        return None


class BorrowService:
    """Business rules for loans and reservations."""

    @staticmethod
    def _verify_identity(student_id) -> Tuple[Optional[User], str]:
        current = auth_service.current_user
        if current is None:
            return None, "Identity verification required: please log in first."
        if current.student_id != student_id and not current.is_administrator:
            return None, "Identity verification failed: you can only operate on your own account."
        user = user_service.get_user_by_id(student_id)
        if user is None:
            return None, "Identity verification failed: the student ID is not registered."
        return user, ""

    @staticmethod
    def _check_ids(student_id, book_id) -> Tuple[str, str, str]:
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return sid, bid, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return sid, bid, msg
        return sid, bid, ""

    # ----- borrowing -----------------------------------------------------------
    def borrow_book(self, student_id, book_id) -> Tuple[bool, str]:
        sid, bid, msg = self._check_ids(student_id, book_id)
        if msg:
            return False, msg
        user, msg = self._verify_identity(sid)
        if user is None:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                record = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)).fetchone()
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, "You have already borrowed this book. Duplicate borrowing is not allowed."
                active = int(conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"])
                limit = borrow_limit_for(user)
                if active >= limit:
                    return False, (f"Borrowing limit reached ({active}/{limit}). "
                                   "Return a book before borrowing another one.")
                has_reservation = record is not None and int(record["BookingState"] or 0) > 0
                available = int(book["NumCanBorrow"] or 0)
                queued = int(book["NumBookinged"] or 0)
                if has_reservation:
                    allowed = available >= 1
                else:
                    allowed = available > queued
                if not allowed:
                    if available <= 0:
                        return False, (f"Insufficient stock for '{title}'. "
                                       "You can join the reservation queue instead.")
                    return False, (f"Available copies of '{title}' are reserved for users "
                                   "in the reservation queue.")
                if has_reservation:
                    cancel_reservation_tx(conn, sid, bid)
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                today = date.today()
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState, CreateTime, UpdateTime) "
                        "VALUES (?, ?, ?, NULL, 1, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                        (sid, bid, today.isoformat()))
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?", (today.isoformat(), sid, bid))
                due = today + timedelta(days=LOAN_PERIOD_DAYS)
        except DatabaseError:
            return False, "Borrowing failed because of a system error. Please try again later."
        log_operation("BORROW", sid, f"book={bid}, due={due.isoformat()}")
        return True, (f"Borrow successful: '{title}' (ID {bid}). "
                      f"Please return it by {due.isoformat()}.")

    # ----- returning -----------------------------------------------------------
    def return_book(self, student_id, book_id) -> Tuple[bool, str]:
        sid, bid, msg = self._check_ids(student_id, book_id)
        if msg:
            return False, msg
        _, msg = self._verify_identity(sid)
        if msg:
            return False, msg
        next_student = None
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid)).fetchone()
                if record is None:
                    return False, "No active loan of this book was found under your account."
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                title = book["BookName"] if book else bid
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?", (date.today().isoformat(), sid, bid))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                head = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1", (bid,)).fetchone()
                if head is not None:
                    next_student = head["StudentId"]
        except DatabaseError:
            return False, "Return failed because of a system error. Please try again later."
        message = f"Return successful: '{title}' (ID {bid}). Stock has been updated."
        log_operation("RETURN", sid, f"book={bid}")
        if next_student:
            message += f" The next user in the reservation queue (student {next_student}) has been notified."
            log_operation("RESERVATION_NOTIFY", next_student, f"book={bid} is available")
        return True, message

    # ----- reservations --------------------------------------------------------
    def reserve_book(self, student_id, book_id) -> Tuple[bool, str]:
        sid, bid, msg = self._check_ids(student_id, book_id)
        if msg:
            return False, msg
        _, msg = self._verify_identity(sid)
        if msg:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                record = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)).fetchone()
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, "You are currently borrowing this book; no reservation is needed."
                if record is not None and int(record["BookingState"] or 0) > 0:
                    return False, (f"You are already in the reservation queue at position "
                                   f"{int(record['BookingState'])}.")
                available = int(book["NumCanBorrow"] or 0)
                queued = int(book["NumBookinged"] or 0)
                if available > queued:
                    return False, f"Copies of '{title}' are available. Please borrow the book directly."
                loans = int(conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,)).fetchone()["c"])
                total_copies = int(book["NumStorage"] or 0) + loans
                if queued >= total_copies:
                    return False, "The reservation queue for this book is full."
                max_pos = int(conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ?",
                    (bid,)).fetchone()["m"])
                position = max_pos + 1
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState, CreateTime, UpdateTime) "
                        "VALUES (?, ?, ?, NULL, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                        (sid, bid, date.today().isoformat(), position))
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 0, BookingState = ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Reservation failed because of a system error. Please try again later."
        log_operation("RESERVE", sid, f"book={bid}, queue={position}")
        return True, (f"Reservation successful for '{title}' (ID {bid}). "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id) -> Tuple[bool, str]:
        sid, bid, msg = self._check_ids(student_id, book_id)
        if msg:
            return False, msg
        _, msg = self._verify_identity(sid)
        if msg:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                if not cancel_reservation_tx(conn, sid, bid):
                    return False, "You do not have an active reservation for this book."
        except DatabaseError:
            return False, "Cancellation failed because of a system error."
        log_operation("RESERVE_CANCEL", sid, f"book={bid}")
        return True, "Reservation cancelled. The queue has been updated."

    # ----- queries -------------------------------------------------------------
    @staticmethod
    def _format_loan(row) -> dict:
        due = due_date_for(row["BorrowTime"])
        return {
            "student_id": row["StudentId"],
            "book_id": row["BookId"],
            "title": row["BookName"] or "(deleted book)",
            "borrow_time": row["BorrowTime"],
            "due_date": due.isoformat() if due else "-",
            "overdue": bool(due and date.today() > due),
        }

    def get_user_records(self, student_id) -> Dict[str, List[dict]]:
        """Return the user's borrowed, reserved and returned records in separate lists."""
        result = {"borrowed": [], "reserved": [], "returned": []}
        sid = "" if student_id is None else str(student_id).strip()
        try:
            rows = db_manager.execute_query(
                "SELECT ur.*, b.BookName FROM user_book ur LEFT JOIN book b ON ur.BookId = b.BookId "
                "WHERE ur.StudentId = ? ORDER BY ur.BorrowTime DESC, ur.BookId", (sid,))
        except DatabaseError:
            return result
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                entry = self._format_loan(row)
                result["borrowed"].append(entry)
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append({
                    "book_id": row["BookId"],
                    "title": row["BookName"] or "(deleted book)",
                    "queue_position": int(row["BookingState"]),
                })
            else:
                result["returned"].append({
                    "book_id": row["BookId"],
                    "title": row["BookName"] or "(deleted book)",
                    "borrow_time": row["BorrowTime"],
                    "return_time": row["ReturnTime"] or "-",
                })
        return result

    def get_all_active_loans(self) -> List[dict]:
        try:
            rows = db_manager.execute_query(
                "SELECT ur.StudentId, ur.BookId, ur.BorrowTime, b.BookName FROM user_book ur "
                "LEFT JOIN book b ON ur.BookId = b.BookId WHERE ur.BorrowState = 1 "
                "ORDER BY ur.BorrowTime, ur.BookId")
        except DatabaseError:
            return []
        return [self._format_loan(row) for row in rows]

    def get_all_reservations(self) -> List[dict]:
        try:
            rows = db_manager.execute_query(
                "SELECT ur.StudentId, ur.BookId, ur.BookingState, b.BookName FROM user_book ur "
                "LEFT JOIN book b ON ur.BookId = b.BookId WHERE ur.BookingState > 0 "
                "ORDER BY ur.BookId, ur.BookingState")
        except DatabaseError:
            return []
        return [{
            "student_id": row["StudentId"],
            "book_id": row["BookId"],
            "title": row["BookName"] or "(deleted book)",
            "queue_position": int(row["BookingState"]),
        } for row in rows]

    def get_all_circulation_records(self, book_id=None) -> List[dict]:
        """Return all circulation records, optionally restricted to one book."""
        sql = ("SELECT ur.StudentId, ur.BookId, ur.BorrowTime, ur.ReturnTime, ur.BorrowState, "
               "ur.BookingState, b.BookName FROM user_book ur "
               "LEFT JOIN book b ON ur.BookId = b.BookId")
        params = ()
        if book_id is not None:
            sql += " WHERE ur.BookId = ?"
            params = (str(book_id).strip(),)
        sql += " ORDER BY ur.BookId, ur.BorrowTime"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        records = []
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                status = "Borrowed"
            elif int(row["BookingState"] or 0) > 0:
                status = "Reserved"
            else:
                status = "Returned"
            records.append({
                "student_id": row["StudentId"],
                "book_id": row["BookId"],
                "title": row["BookName"] or "(deleted book)",
                "borrow_time": row["BorrowTime"],
                "return_time": row["ReturnTime"] or "-",
                "status": status,
                "queue_position": int(row["BookingState"] or 0),
            })
        return records


borrow_service = BorrowService()
