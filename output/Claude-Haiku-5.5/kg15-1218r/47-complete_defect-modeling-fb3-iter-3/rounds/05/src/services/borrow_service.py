"""Circulation service: borrowing, returning, reservations and status queries."""
from datetime import date, timedelta

from config.settings import LIBRARY_SETTINGS
from models.circulation import Circulation, parse_date
from services.auth_service import auth_service
from services.book_service import book_service
from services.queue_helper import PENDING_SQL, renumber_queue
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

MAX_BORROW_LIMIT = LIBRARY_SETTINGS["max_borrow_limit"]
LOAN_PERIOD_DAYS = LIBRARY_SETTINGS["loan_period_days"]

_CIRC_QUERY = (
    "SELECT ur.*, b.BookName AS BookName, u.Name AS UserName "
    "FROM user_book ur "
    "LEFT JOIN book b ON b.BookId = ur.BookId "
    "LEFT JOIN user u ON u.StudentId = ur.StudentId "
)


class BorrowService:
    """Business rules for loans and reservations."""

    @staticmethod
    def _check_ids(student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        ok, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid, bid = str(student_id).strip(), str(book_id).strip()
        if not auth_service.is_logged_in():
            return False, "You must log in before borrowing books."
        if auth_service.current_user.student_id != sid:
            return False, "You can only borrow books with the account you are logged in with."
        if user_service.get_user_by_id(sid) is None:
            return False, f"User '{sid}' does not exist."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                if active >= MAX_BORROW_LIMIT:
                    return False, (f"Borrowing limit reached: the maximum of {MAX_BORROW_LIMIT} "
                                   f"books can be borrowed at a time (you currently hold {active}). "
                                   "Please return a book first.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, f"Book with ID '{bid}' does not exist."
                already = conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid)).fetchone()
                if already is not None:
                    return False, "You have already borrowed this book."
                own = conn.execute(
                    f"SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? "
                    f"AND BookId = ? AND {PENDING_SQL}", (sid, bid)).fetchone()
                available = book["NumCanBorrow"]
                ahead = own["BookingState"] - 1 if own is not None else book["NumBookinged"]
                if available <= ahead:
                    if available <= 0:
                        return False, ("Insufficient stock: no copy is available. "
                                       "Use the reserve function to join the waiting queue.")
                    return False, ("Insufficient stock: the available copies are held for "
                                   "readers ahead of you in the reservation queue.")
                today = date.today()
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                if own is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today.isoformat(), own["RecordId"]))
                    renumber_queue(conn, bid)
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today.isoformat()))
                title = book["BookName"]
        except Exception as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrow failed because of a system error. No changes were made."
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid}")
        return True, f"Borrow successful! '{title}' (ID: {bid}) is due on {due.isoformat()}."

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        ok, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid, bid = str(student_id).strip(), str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY RecordId LIMIT 1", (sid, bid)).fetchone()
                if loan is None:
                    return False, "No active loan of this book was found for this user."
                today = date.today()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today.isoformat(), loan["RecordId"]))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                title_row = conn.execute("SELECT BookName FROM book WHERE BookId = ?",
                                         (bid,)).fetchone()
                head = conn.execute(
                    f"SELECT StudentId FROM user_book WHERE BookId = ? AND {PENDING_SQL} "
                    "ORDER BY BookingState LIMIT 1", (bid,)).fetchone()
                borrowed_on = parse_date(loan["BorrowTime"])
        except Exception as exc:
            log_error("return_book", str(exc))
            return False, "Return failed because of a system error. No changes were made."

        title = title_row["BookName"] if title_row else bid
        message = f"Return successful! '{title}' (ID: {bid}) is back on the shelf."
        if borrowed_on is not None:
            late_days = (today - borrowed_on).days - LOAN_PERIOD_DAYS
            if late_days > 0:
                message += f" Note: returned {late_days} day(s) after the due date."
        log_operation("RETURN", sid, f"book={bid}")
        if head is not None:
            next_reader = head["StudentId"]
            message += (f" Reservation queue: reader {next_reader} is next in line "
                        "and has been notified.")
            log_system_event("NOTIFY_RESERVATION", f"book={bid} student={next_reader}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book.

        Returns (bool success, str message); the message contains the queue number.
        """
        ok, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid, bid = str(student_id).strip(), str(book_id).strip()
        if user_service.get_user_by_id(sid) is None:
            return False, f"User '{sid}' does not exist."
        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, f"Book with ID '{bid}' does not exist."
                on_loan_by_me = conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid)).fetchone()
                if on_loan_by_me is not None:
                    return False, "You currently have this book on loan."
                own = conn.execute(
                    f"SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {PENDING_SQL}", (sid, bid)).fetchone()
                if own is not None:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {own['BookingState']}).")
                queued = book["NumBookinged"]
                if book["NumCanBorrow"] > queued:
                    return False, ("This book is currently available. "
                                   "Please borrow it directly instead of reserving it.")
                on_loan = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,)).fetchone()["c"]
                capacity = book["NumStorage"] + on_loan
                if queued >= capacity:
                    return False, (f"Reservation queue is full: the book has {capacity} copies "
                                   "and all of them are already reserved.")
                position = queued + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                    "BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, date.today().isoformat(), position))
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (position, bid))
                title = book["BookName"]
        except Exception as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed because of a system error. No changes were made."
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, (f"Reservation successful! '{title}' (ID: {bid}). "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        """Cancel a pending reservation. Returns (bool success, str message)."""
        ok, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid, bid = str(student_id).strip(), str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                own = conn.execute(
                    f"SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {PENDING_SQL}", (sid, bid)).fetchone()
                if own is None:
                    return False, "You have no pending reservation for this book."
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (own["RecordId"],))
                renumber_queue(conn, bid)
        except Exception as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed because of a system error."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, "Your reservation has been cancelled and the queue was updated."

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]}."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            _CIRC_QUERY + "WHERE ur.StudentId = ? ORDER BY ur.BorrowTime DESC, ur.RecordId DESC",
            (sid,))
        records = [Circulation.from_row(row) for row in rows]
        return {
            "borrowed": [r for r in records if r.is_loan],
            "reservations": [r for r in records if r.is_reservation],
            "history": [r for r in records if r.is_returned],
        }

    def get_all_loans(self):
        rows = db_manager.execute_query(
            _CIRC_QUERY + "WHERE ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId")
        return [Circulation.from_row(row) for row in rows]

    def get_all_reservations(self):
        rows = db_manager.execute_query(
            _CIRC_QUERY + f"WHERE {PENDING_SQL.replace('BorrowState', 'ur.BorrowState').replace('ReturnTime', 'ur.ReturnTime').replace('BookingState', 'ur.BookingState')} "
            "ORDER BY ur.BookId, ur.BookingState")
        return [Circulation.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Detailed status of a book: copies, active loans and reservation queue."""
        bid = str(book_id or "").strip()
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        loans = db_manager.execute_query(
            _CIRC_QUERY + "WHERE ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime",
            (bid,))
        reservations = db_manager.execute_query(
            _CIRC_QUERY + f"WHERE ur.BookId = ? AND {PENDING_SQL.replace('BorrowState', 'ur.BorrowState').replace('ReturnTime', 'ur.ReturnTime').replace('BookingState', 'ur.BookingState')} "
            "ORDER BY ur.BookingState", (bid,))
        return {
            "book": book,
            "loans": [Circulation.from_row(r) for r in loans],
            "reservations": [Circulation.from_row(r) for r in reservations],
        }


borrow_service = BorrowService()
