"""Circulation service: borrowing, returning, reserving and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT_ADMIN, MAX_BORROW_LIMIT_USER
from models.entities import circulation_entry
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation, log_system_event


class _Rejected(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class BorrowService:
    def max_borrow_limit(self, user) -> int:
        return MAX_BORROW_LIMIT_ADMIN if user.is_administrator else MAX_BORROW_LIMIT_USER

    def _check_identity(self, student_id):
        current = auth_service.current_user
        if current is not None and not current.is_administrator and current.student_id != student_id:
            return False, "Identity check failed: you can only operate on your own account."
        return True, ""

    def _get_record(self, student_id, book_id):
        rows = db_manager.execute_query(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
        )
        return rows[0] if rows else None

    def _count_active_loans(self, student_id) -> int:
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        )
        return rows[0]["cnt"] if rows else 0

    def borrow_book(self, student_id, book_id):
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        ok, msg = self._check_identity(sid)
        if not ok:
            return False, msg
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, "Identity verification failed: this student ID is not registered. Please log in first."
        book = book_service.get_book_by_id(bid)
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        try:
            record = self._get_record(sid, bid)
            if record is not None and int(record["BorrowState"]) == 1:
                return False, f"Duplicate borrowing: you already have '{book.book_name}' on loan. Return it before borrowing again."
            active = self._count_active_loans(sid)
            limit = self.max_borrow_limit(user)
            if active >= limit:
                return False, f"Borrowing limit reached: {active}/{limit} books on loan. Return a book before borrowing another."
            if book.num_can_borrow <= 0:
                return False, f"Insufficient stock: no available copies of '{book.book_name}'. You may reserve it instead."
            with db_manager.transaction() as conn:
                cur = conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumCanBorrow > 0",
                    (bid,),
                )
                if cur.rowcount != 1:
                    raise _Rejected(f"Insufficient stock: no available copies of '{book.book_name}'.")
                if record is not None and int(record["BookingState"] or 0) > 0:
                    conn.execute(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?",
                        (bid,),
                    )
                today = date.today().isoformat()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0) "
                    "ON CONFLICT(StudentId, BookId) DO UPDATE SET BorrowTime = excluded.BorrowTime, "
                    "ReturnTime = NULL, BorrowState = 1, BookingState = 0, UpdateTime = CURRENT_TIMESTAMP",
                    (sid, bid, today),
                )
                row = conn.execute("SELECT BookName, NumStorage FROM book WHERE BookId = ?", (bid,)).fetchone()
                title, stock = row["BookName"], row["NumStorage"]
        except _Rejected as rej:
            return False, rej.message
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid} due={due.isoformat()}")
        return True, (
            f"Borrow successful! '{title}' (ID {bid}) borrowed on {today}, due {due.isoformat()}. "
            f"Remaining stock: {stock}."
        )

    def return_book(self, student_id, book_id):
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        ok, msg = self._check_identity(sid)
        if not ok:
            return False, msg
        try:
            record = self._get_record(sid, bid)
            if record is None or int(record["BorrowState"]) != 1:
                return False, "No active loan found for this book under this student ID."
            book = book_service.get_book_by_id(bid)
            if book is None:
                return False, f"Book ID '{bid}' does not exist."
            today = date.today()
            late_days = 0
            try:
                borrowed_on = date.fromisoformat(str(record["BorrowTime"]))
                late_days = max(0, (today - borrowed_on).days - LOAN_PERIOD_DAYS)
            except ValueError:
                late_days = 0
            with db_manager.transaction() as conn:
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (today.isoformat(), sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                head = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState ASC LIMIT 1",
                    (bid,),
                ).fetchone()
                stock = conn.execute("SELECT NumStorage FROM book WHERE BookId = ?", (bid,)).fetchone()["NumStorage"]
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        message = f"Return successful! '{book.book_name}' (ID {bid}) returned on {today.isoformat()}. Stock now {stock}."
        if late_days:
            message += f" Note: the book was returned {late_days} day(s) after the due date."
        if head is not None:
            next_sid = head["StudentId"]
            log_system_event("RESERVATION_NOTICE", f"book={bid} notify={next_sid}")
            message += f" Next in the reservation queue (student {next_sid}) has been notified that a copy is available."
        log_operation("RETURN", sid, f"book={bid} late_days={late_days}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        ok, msg = self._check_identity(sid)
        if not ok:
            return False, msg
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, "Identity verification failed: this student ID is not registered."
        book = book_service.get_book_by_id(bid)
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        try:
            record = self._get_record(sid, bid)
            if record is not None and int(record["BorrowState"]) == 1:
                return False, "You currently have this book on loan; no reservation is needed."
            if record is not None and int(record["BookingState"] or 0) > 0:
                return False, f"You are already in the reservation queue for this book at position {record['BookingState']}."
            if book.num_can_borrow > 0:
                return False, "Copies are currently available. Please borrow the book instead of reserving it."
            loans = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
            )
            total_copies = book.num_storage + (loans[0]["cnt"] if loans else 0)
            if book.num_bookinged >= total_copies:
                return False, f"The reservation queue is full ({book.num_bookinged} reservation(s) for {total_copies} copies)."
            with db_manager.transaction() as conn:
                pos = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS pos FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["pos"]
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?) "
                    "ON CONFLICT(StudentId, BookId) DO UPDATE SET BorrowTime = excluded.BorrowTime, "
                    "ReturnTime = NULL, BorrowState = 0, BookingState = excluded.BookingState, "
                    "UpdateTime = CURRENT_TIMESTAMP",
                    (sid, bid, date.today().isoformat(), pos),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("RESERVE", sid, f"book={bid} queue={pos}")
        return True, f"Reservation successful! You are number {pos} in the queue for '{book.book_name}' (ID {bid})."

    def get_circulation_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'past': [...]} for a user."""
        empty = {"current": [], "reservations": [], "past": []}
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
                (student_id,),
            )
        except DatabaseError:
            return empty
        entries = [circulation_entry(row) for row in rows]
        return {
            "current": [e for e in entries if e["borrowed"]],
            "reservations": [e for e in entries if not e["borrowed"] and e["queue_position"] > 0],
            "past": [e for e in entries if not e["borrowed"] and e["queue_position"] == 0 and e["return_time"]],
        }

    def get_active_loans(self, overdue_only=False):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime ASC"
            )
        except DatabaseError:
            return []
        entries = [circulation_entry(row) for row in rows]
        if overdue_only:
            entries = [e for e in entries if e["overdue"]]
        return entries

    def get_reservation_queue(self, book_id):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState ASC",
                (str(book_id).strip(),),
            )
        except DatabaseError:
            return []
        return [circulation_entry(row) for row in rows]


borrow_service = BorrowService()
