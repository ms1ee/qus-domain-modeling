"""Circulation services: borrowing, returning, reservations and history."""
import sqlite3
from datetime import date, datetime, timedelta

from config.settings import ADMIN_BORROW_LIMIT, LOAN_PERIOD_DAYS, USER_BORROW_LIMIT
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import BusinessError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _today():
    return date.today().isoformat()


def _parse_date(text):
    try:
        return datetime.strptime(str(text), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class BorrowService:
    # ----- helpers -----
    @staticmethod
    def _verify_identity(student_id):
        sid = str(student_id or "").strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, "Identity verification failed: " + msg
        user = user_service.get_user_by_id(sid)
        if user is None:
            return None, "Identity verification failed: this student ID is not registered."
        return user, ""

    @staticmethod
    def _check_session(sid):
        """Session-based identity check. Returns an error message or None."""
        current = auth_service.current_user
        if current is None:
            if auth_service.session_ended:
                return "Authentication required: please log in before borrowing."
            return None
        if not current.is_admin_user and current.student_id != sid:
            return "Permission denied: you can only borrow books for your own account."
        return None

    @staticmethod
    def _normalize_book_id(book_id):
        bid = str(book_id or "").strip()
        ok, msg = validator.validate_book_id(bid)
        return (bid, None) if ok else (None, msg)

    @staticmethod
    def _limit_for(user):
        return ADMIN_BORROW_LIMIT if user.is_admin_user else USER_BORROW_LIMIT

    @staticmethod
    def _fetch_book(conn, bid):
        row = conn.execute(
            "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
            (bid,),
        ).fetchone()
        if row is None:
            raise BusinessError("Book ID not found in the library catalogue.")
        return row

    @staticmethod
    def _fetch_record(conn, sid, bid):
        return conn.execute(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
        ).fetchone()

    @staticmethod
    def _count_active(conn, sid):
        return conn.execute(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        ).fetchone()["c"]

    @staticmethod
    def _annotate(entry, today):
        if entry["BorrowState"] == 1:
            borrowed = _parse_date(entry["BorrowTime"])
            due = borrowed + timedelta(days=LOAN_PERIOD_DAYS) if borrowed else None
            entry["due_date"] = due.isoformat() if due else "-"
            entry["overdue"] = bool(due and today > due)
            entry["status"] = "OVERDUE" if entry["overdue"] else "On loan"
        elif entry["BookingState"] > 0:
            entry["status"] = f"Queue #{entry['BookingState']}"
        else:
            entry["status"] = "Returned"
        return entry

    # ----- circulation operations -----
    def borrow_book(self, student_id, book_id):
        session_error = self._check_session(str(student_id or "").strip())
        if session_error:
            return False, session_error
        user, error = self._verify_identity(student_id)
        if user is None:
            return False, error
        bid, error = self._normalize_book_id(book_id)
        if error:
            return False, error
        sid = user.student_id
        today = _today()
        try:
            with db_manager.transaction() as conn:
                book = self._fetch_book(conn, bid)
                record = self._fetch_record(conn, sid, bid)
                if record is not None and record["BorrowState"] == 1:
                    raise BusinessError("Duplicate borrowing: you already have this book on loan. "
                                        "Return it before borrowing again.")
                if record is not None and record["BookingState"] > 0:
                    raise BusinessError("You are already in the reservation queue for this book "
                                        f"(position {record['BookingState']}).")
                limit = self._limit_for(user)
                if self._count_active(conn, sid) >= limit:
                    raise BusinessError(f"Borrowing limit reached: {user.role_name} accounts may hold "
                                        f"at most {limit} book(s). Return a book first.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessError(f"Insufficient stock: '{book['BookName']}' has no copies "
                                        "available. You can reserve it instead.")
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, DB_ERROR_MESSAGE
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BORROW", sid, f"book={bid}")
        return True, f"Borrow successful! '{title}' (ID: {bid}) borrowed on {today}, due on {due}."

    def return_book(self, student_id, book_id):
        user, error = self._verify_identity(student_id)
        if user is None:
            return False, error
        bid, error = self._normalize_book_id(book_id)
        if error:
            return False, error
        sid = user.student_id
        today = _today()
        notified = None
        try:
            with db_manager.transaction() as conn:
                book = self._fetch_book(conn, bid)
                record = self._fetch_record(conn, sid, bid)
                if record is None or record["BorrowState"] != 1:
                    raise BusinessError("No active loan of this book was found for this student.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                # Process the reservation queue in order (first come, first served).
                nxt = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1", (bid,),
                ).fetchone()
                if nxt is not None:
                    notified = nxt["StudentId"]
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, notified, bid),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (bid,),
                    )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("RETURN", sid, f"book={bid}")
        message = f"Return successful! '{title}' (ID: {bid}) returned on {today}."
        if notified:
            message += f" The copy was passed to the next reservation holder ({notified})."
        return True, message

    def reserve_book(self, student_id, book_id):
        user, error = self._verify_identity(student_id)
        if user is None:
            return False, error
        bid, error = self._normalize_book_id(book_id)
        if error:
            return False, error
        sid = user.student_id
        today = _today()
        try:
            with db_manager.transaction() as conn:
                book = self._fetch_book(conn, bid)
                record = self._fetch_record(conn, sid, bid)
                if record is not None and record["BorrowState"] == 1:
                    raise BusinessError("You are currently borrowing this book; no reservation is needed.")
                if record is not None and record["BookingState"] > 0:
                    raise BusinessError("You are already in the reservation queue for this book "
                                        f"(position {record['BookingState']}).")
                if book["NumCanBorrow"] > 0:
                    raise BusinessError("Copies are currently available. Please borrow the book instead of reserving it.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError("The reservation queue is full (reservations cannot exceed the stock quantity).")
                position = book["NumBookinged"] + 1
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, BorrowState = 0, BorrowTime = ?, ReturnTime = NULL, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (position, today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, (f"Reservation successful for '{title}'. Your queue number is {position}. "
                      "You will be served in order when a copy is returned.")

    def cancel_reservation(self, student_id, book_id):
        user, error = self._verify_identity(student_id)
        if user is None:
            return False, error
        bid, error = self._normalize_book_id(book_id)
        if error:
            return False, error
        sid = user.student_id
        try:
            with db_manager.transaction() as conn:
                self._fetch_book(conn, bid)
                record = self._fetch_record(conn, sid, bid)
                if record is None or record["BookingState"] <= 0:
                    raise BusinessError("No reservation was found for this book.")
                old = record["BookingState"]
                conn.execute(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?", (sid, bid),
                )
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                    (bid, old),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("cancel_reservation", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    # ----- queries -----
    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a student."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.UpdateTime DESC", (sid,),
        )
        today = date.today()
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            entry = self._annotate(dict(row), today)
            if entry["BorrowState"] == 1:
                result["borrowed"].append(entry)
            elif entry["BookingState"] > 0:
                result["reserved"].append(entry)
            else:
                result["returned"].append(entry)
        return result

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.BorrowState, ub.BookingState, "
            "b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId",
        )
        today = date.today()
        return [self._annotate(dict(row), today) for row in rows]

    def get_all_reservations(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BookingState, b.BookName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0 "
            "ORDER BY ub.BookId, ub.BookingState",
        )
        return [dict(row) for row in rows]


borrow_service = BorrowService()
