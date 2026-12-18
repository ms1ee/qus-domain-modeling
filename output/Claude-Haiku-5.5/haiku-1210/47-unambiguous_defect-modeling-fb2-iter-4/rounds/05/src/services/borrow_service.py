"""Circulation service: borrowing, returning, reserving and personal records."""
import sqlite3
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service, current_actor
from services.reservation_helper import remove_reservation
from services.user_service import user_service
from utils.database import BusinessError, db_manager, fetch_rows
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def parse_date(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def compute_due(borrow_time):
    """Return (due_date_iso, is_overdue) for a loan starting at borrow_time."""
    start = parse_date(borrow_time)
    if start is None:
        return None, False
    due = start + timedelta(days=LOAN_PERIOD_DAYS)
    return due.isoformat(), date.today() > due


def _normalize(student_id, book_id):
    sid = clean_text(student_id)
    bid = clean_text(book_id)
    ok, msg = validator.validate_student_id(sid)
    if not ok:
        return None, None, msg
    ok, msg = validator.validate_book_id(bid)
    if not ok:
        return None, None, msg
    return sid, bid, None


def _check_identity(sid):
    """Session check: a user must be logged in, and regular users may only act for themselves."""
    user = auth_service.current_user
    if user is None:
        return "Authentication required: please log in before borrowing books."
    if not user.is_admin_user and user.student_id != sid:
        return "Identity check failed: regular users can only borrow books for their own student ID."
    return None


def _get_book(conn, bid):
    rows = fetch_rows(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
    if not rows:
        raise BusinessError(f"Book ID '{bid}' does not exist.")
    return rows[0]


def _get_record(conn, sid, bid):
    rows = fetch_rows(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
    return rows[0] if rows else None


def _count(conn, sql, params):
    rows = fetch_rows(conn, sql, params)
    return rows[0]["c"] if rows else 0


class BorrowService:
    def borrow_book(self, student_id, book_id):
        sid, bid, err = _normalize(student_id, book_id)
        if err:
            return False, err
        identity_error = _check_identity(sid)
        if identity_error:
            return False, identity_error
        if user_service.get_user_by_id(sid) is None:
            return False, f"Identity check failed: student ID '{sid}' is not registered."
        try:
            with db_manager.transaction() as conn:
                user_rows = fetch_rows(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not user_rows:
                    raise BusinessError(f"Identity check failed: student ID '{sid}' is not registered.")
                book = _get_book(conn, bid)
                title = book["BookName"]
                record = _get_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    raise BusinessError(
                        f"Duplicate borrow: you already have '{title}' on loan. "
                        "Return it before borrowing it again.")
                role = "admin" if user_rows[0]["IsAdmin"] else "user"
                limit = BORROW_LIMITS[role]
                active = _count(conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if active >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached: {role} accounts may hold at most {limit} books "
                        f"at a time (you have {active}). Return a book first.")
                if book["NumCanBorrow"] <= 0 or book["NumStorage"] <= 0:
                    raise BusinessError(
                        f"Insufficient stock: no copies of '{title}' are available right now. "
                        "You can place a reservation instead.")
                if record and record["BookingState"] > 0:
                    remove_reservation(conn, sid, bid)  # reservation fulfilled by this loan
                today = date.today().isoformat()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                remaining = book["NumStorage"] - 1
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BORROW", str(exc))
            return False, DB_ERROR_MSG
        due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid} due={due.isoformat()}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}). Borrow date: {today}, "
                      f"due date: {due.isoformat()}. Remaining stock: {remaining}.")

    def return_book(self, student_id, book_id):
        sid, bid, err = _normalize(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                book = _get_book(conn, bid)
                record = fetch_rows(conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid))
                if not record:
                    raise BusinessError("No active loan found: this book is not currently borrowed under this student ID.")
                _, overdue = compute_due(record[0]["BorrowTime"])
                today = date.today().isoformat()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                next_rows = fetch_rows(conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("RETURN", str(exc))
            return False, DB_ERROR_MSG
        log_operation("RETURN", sid, f"book={bid} overdue={overdue}")
        message = f"Return successful! '{title}' (ID: {bid}) returned on {today}."
        if overdue:
            message += " Note: this book was returned after its due date."
        if next_rows:
            nxt = next_rows[0]["StudentId"]
            message += f" Reservation queue: student {nxt} is first in line and has been notified."
            log_operation("NOTIFY_RESERVATION", nxt, f"book={bid} available")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, err = _normalize(student_id, book_id)
        if err:
            return False, err
        if user_service.get_user_by_id(sid) is None:
            return False, f"Identity check failed: student ID '{sid}' is not registered."
        try:
            with db_manager.transaction() as conn:
                book = _get_book(conn, bid)
                title = book["BookName"]
                record = _get_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    raise BusinessError("You already have this book on loan; a reservation is not needed.")
                if record and record["BookingState"] > 0:
                    raise BusinessError(
                        f"You already hold queue position {record['BookingState']} for this book.")
                if book["NumCanBorrow"] > 0:
                    raise BusinessError(
                        f"Copies of '{title}' are currently available. Please borrow it directly.")
                loans = _count(conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
                total_copies = book["NumStorage"] + loans
                if book["NumBookinged"] >= total_copies:
                    raise BusinessError(
                        f"The reservation queue for '{title}' is full (maximum {total_copies}).")
                position = _count(conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS c FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0", (bid,))
                position += 1
                today = date.today().isoformat()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, today, position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("RESERVE", str(exc))
            return False, DB_ERROR_MSG
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, err = _normalize(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                _get_book(conn, bid)
                if not remove_reservation(conn, sid, bid):
                    raise BusinessError("No pending reservation found for this book under this student ID.")
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("CANCEL_RESERVE", str(exc))
            return False, DB_ERROR_MSG
        log_operation("CANCEL_RESERVE", sid, f"book={bid}")
        return True, f"Reservation for book '{bid}' has been cancelled."

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]}."""
        result = {"borrowed": [], "reserved": [], "returned": []}
        sid = clean_text(student_id)
        if not sid:
            return result
        rows = db_manager.execute_query(
            """SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime,
                      ub.BorrowState, ub.BookingState
               FROM user_book ub JOIN book b ON b.BookId = ub.BookId
               WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId""", (sid,))
        for r in rows:
            due, overdue = compute_due(r["BorrowTime"]) if r["BorrowState"] == 1 else (None, False)
            item = {
                "book_id": r["BookId"],
                "title": r["BookName"],
                "borrow_time": r["BorrowTime"],
                "return_time": r["ReturnTime"],
                "due_date": due,
                "overdue": overdue,
                "queue_position": r["BookingState"],
            }
            if r["BorrowState"] == 1:
                result["borrowed"].append(item)
            elif r["BookingState"] > 0:
                result["reserved"].append(item)
            else:
                result["returned"].append(item)
        return result


borrow_service = BorrowService()
