"""Circulation service: borrowing, returning, reservations and circulation queries."""
import datetime as dt

from config.settings import DATE_FORMAT, LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services import inventory
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import GENERIC_DB_ERROR, db_manager, db_safe
from utils.logger import log_operation, log_system_event


def _clean(value):
    return "" if value is None else str(value).strip()


def _parse_date(text):
    return dt.datetime.strptime(str(text)[:10], DATE_FORMAT).date()


def _today_str():
    return dt.date.today().strftime(DATE_FORMAT)


def _verify_session(student_id):
    """Identity verification: a user must be logged in and act only on their own account.

    Returns an error message, or None when the identity is verified.
    """
    if not student_id:
        return "Identity verification failed: please log in first."
    current = auth_service.current_user
    if current is None:
        return "Identity verification failed: please log in first."
    if current.student_id != student_id:
        return "Identity verification failed: you can only perform this action for your own account."
    return None


class BorrowService:
    def __init__(self):
        self.db = db_manager

    @db_safe((False, GENERIC_DB_ERROR))
    def borrow_book(self, student_id, book_id):
        """Borrow a book after identity, stock, duplicate and limit checks."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        identity_error = _verify_session(sid)
        if identity_error is not None:
            return False, identity_error
        with self.db.transaction() as conn:
            user = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                return False, "Identity verification failed: student ID is not registered."
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                return False, f"Book '{bid}' was not found."
            record = conn.execute(
                "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
            ).fetchone()
            if record is not None and int(record["BorrowState"] or 0) == 1:
                return False, "Duplicate borrow: you already have this book on loan. Return it before borrowing again."
            active = conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
            ).fetchone()
            limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_USER
            if int(active["c"]) >= limit:
                return False, f"Borrowing limit reached: you may hold at most {limit} books."
            position = int(record["BookingState"] or 0) if record is not None else 0
            if position > 0:
                ahead = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0 AND BookingState < ?",
                    (bid, position),
                ).fetchone()["c"]
            else:
                ahead = inventory.count_reservations(conn, bid)
            available = int(book["NumCanBorrow"] or 0)
            title = book["BookName"]
            if available <= 0:
                return False, (
                    f"Insufficient stock: no copies of '{title}' are available. "
                    "You can reserve it to join the queue."
                )
            if available <= ahead:
                return False, (
                    "Insufficient stock for you: the remaining copies are reserved for users ahead in the queue. "
                    "Please reserve the book instead."
                )
            today = _today_str()
            if record is None:
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
            else:
                conn.execute(
                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                if position > 0:
                    inventory.renumber_queue(conn, bid)
            inventory.sync_book_counters(conn, bid)
            left = conn.execute("SELECT NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()[0]
        due = (dt.date.today() + dt.timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)
        log_operation("BORROW", auth_service.operator_id(), f"student_id={sid} book_id={bid}")
        return True, (
            f"Borrow successful! '{title}' ({bid}) borrowed on {today}, due {due}. "
            f"Copies still available: {left}."
        )

    @db_safe((False, GENERIC_DB_ERROR))
    def return_book(self, student_id, book_id):
        """Return a borrowed book and notify the next user in the reservation queue."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        with self.db.transaction() as conn:
            record = conn.execute(
                "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
            ).fetchone()
            if record is None:
                return False, "No active loan found for this book under the given student ID."
            today = dt.date.today()
            today_text = today.strftime(DATE_FORMAT)
            days_held = (today - _parse_date(record["BorrowTime"])).days
            conn.execute(
                "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE StudentId = ? AND BookId = ?",
                (today_text, sid, bid),
            )
            inventory.sync_book_counters(conn, bid)
            book = conn.execute("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()
            next_row = conn.execute(
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState LIMIT 1",
                (bid,),
            ).fetchone()
        message = (
            f"Return successful! '{book['BookName']}' ({bid}) returned on {today_text}. "
            f"Copies available: {book['NumCanBorrow']}."
        )
        if days_held > LOAN_PERIOD_DAYS:
            message += f" Note: the book was returned after the {LOAN_PERIOD_DAYS}-day loan period (overdue)."
        if next_row is not None:
            next_sid = next_row["StudentId"]
            message += f" Reservation queue: user {next_sid} is first in line and has been notified."
            log_system_event("RESERVATION_NOTIFY", f"book_id={bid} next_user={next_sid}")
        log_operation("RETURN", auth_service.operator_id(), f"student_id={sid} book_id={bid}")
        return True, message

    @db_safe((False, GENERIC_DB_ERROR))
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that has no copies available."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        identity_error = _verify_session(sid)
        if identity_error is not None:
            return False, identity_error
        with self.db.transaction() as conn:
            user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                return False, "Identity verification failed: student ID is not registered."
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                return False, f"Book '{bid}' was not found."
            record = conn.execute(
                "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
            ).fetchone()
            if record is not None and int(record["BorrowState"] or 0) == 1:
                return False, "You already have this book on loan."
            if record is not None and int(record["BookingState"] or 0) > 0:
                return False, f"You are already in the reservation queue for this book at position {record['BookingState']}."
            if int(book["NumCanBorrow"] or 0) > 0:
                return False, "Copies of this book are available. Please borrow it directly instead of reserving."
            queued = inventory.count_reservations(conn, bid)
            if queued >= int(book["NumStorage"] or 0):
                return False, "The reservation queue for this book is full."
            position = inventory.next_queue_position(conn, bid)
            if record is None:
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today_str(), position),
                )
            else:
                conn.execute(
                    "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (position, sid, bid),
                )
            inventory.sync_book_counters(conn, bid)
            title = book["BookName"]
        log_operation("RESERVE", auth_service.operator_id(), f"student_id={sid} book_id={bid} queue={position}")
        return True, (
            f"Reservation successful! You are number {position} in the queue for '{title}'. "
            "You can borrow it when a copy is returned."
        )

    @db_safe((False, GENERIC_DB_ERROR))
    def cancel_reservation(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        with self.db.transaction() as conn:
            removed = inventory.cancel_reservation(conn, sid, bid)
        if not removed:
            return False, "No reservation found for this book under the given student ID."
        log_operation("RESERVE_CANCEL", auth_service.operator_id(), f"student_id={sid} book_id={bid}")
        return True, f"Reservation for book '{bid}' has been cancelled."

    @staticmethod
    def _annotate(row):
        item = dict(row)
        item["borrowed"] = int(item.get("BorrowState") or 0) == 1
        if item["borrowed"]:
            due = _parse_date(item["BorrowTime"]) + dt.timedelta(days=LOAN_PERIOD_DAYS)
            item["due_date"] = due.strftime(DATE_FORMAT)
            item["overdue"] = dt.date.today() > due
        else:
            item["due_date"] = None
            item["overdue"] = False
        return item

    @db_safe(None)
    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a user."""
        rows = self.db.execute_query(
            "SELECT ub.*, b.BookName, b.Auth FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
            (_clean(student_id),),
        )
        result = {"borrowed": [], "reservations": [], "history": []}
        for row in rows:
            item = self._annotate(row)
            if item["borrowed"]:
                result["borrowed"].append(item)
            elif int(item.get("BookingState") or 0) > 0:
                result["reservations"].append(item)
            elif item.get("ReturnTime"):
                result["history"].append(item)
        return result

    @db_safe(None)
    def get_book_status(self, book_id):
        """Return book details with current loans and the reservation queue, or None."""
        bid = _clean(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        loans = self.db.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        queue = self.db.execute_query(
            "SELECT ub.BookingState, ub.StudentId, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        return {"book": book, "loans": loans, "queue": queue}

    @db_safe(None)
    def get_all_active_loans(self):
        return self.db.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )

    @db_safe(None)
    def get_all_reservations(self):
        return self.db.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
