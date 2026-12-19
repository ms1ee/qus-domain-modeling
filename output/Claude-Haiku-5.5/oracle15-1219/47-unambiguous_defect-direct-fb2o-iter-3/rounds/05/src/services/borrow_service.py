"""Circulation service: borrowing, returning, reserving and circulation queries."""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.inventory import add_to_queue, count_active_loans, queue_head, remove_from_queue
from services.session import actor, session
from utils.database import DatabaseError, db_manager, fetch_one
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _parse_date(text):
    try:
        return datetime.strptime(str(text), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class BorrowService:
    def _validate_ids(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        return True, ""

    def _check_identity(self, student_id):
        """User must be logged in; a non-administrator may only borrow for their own account."""
        current = session.current_user
        if current is None:
            return False, "Please log in before borrowing books."
        if not current.get("IsAdmin") and current["StudentId"] != student_id:
            return False, ("Identity check failed: you can only borrow books for your own "
                           "student account.")
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, msg = self._validate_ids(sid, bid)
        if not ok:
            return False, msg
        ok, msg = self._check_identity(sid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"Identity check failed: student ID '{sid}' is not registered."
                book = fetch_one(conn, "SELECT BookName, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                                 (bid,))
                if book is None:
                    return False, f"Book '{bid}' does not exist."
                title = book["BookName"]
                record = fetch_one(conn, "SELECT BorrowState, BookingState FROM user_book "
                                         "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record and record["BorrowState"] == 1:
                    return False, f"Duplicate borrowing: you already have '{title}' on loan."
                role = "admin" if user["IsAdmin"] else "user"
                limit = BORROW_LIMITS[role]
                active = count_active_loans(conn, sid)
                if active >= limit:
                    return False, (f"Borrowing limit reached: {active}/{limit} books for {role} accounts. "
                                   "Return a book before borrowing another.")
                if book["NumCanBorrow"] <= 0:
                    return False, f"Insufficient stock for '{title}'. Please reserve it to join the queue."
                position = record["BookingState"] if record else 0
                if book["NumBookinged"] > 0 and position != 1:
                    return False, (f"'{title}' is being held for the reservation queue. "
                                   "Your request was not accepted.")
                if position:
                    remove_from_queue(conn, sid, bid)
                today = date.today()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today.isoformat()),
                    )
                conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed because of a database error. No changes were made."
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow", actor(), f"student_id={sid} book_id={bid}")
        return True, (f"Borrow successful! '{title}' is now on loan to {sid}.\n"
                      f"  Borrow date: {today.isoformat()}   Due date: {due.isoformat()}\n"
                      f"  Remaining borrowing quota: {limit - active - 1} of {limit}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, msg = self._validate_ids(sid, bid)
        if not ok:
            return False, msg
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT BorrowTime, BorrowState FROM user_book "
                                         "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is None or record["BorrowState"] != 1:
                    return False, f"No active loan of book '{bid}' was found for {sid}."
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = book["BookName"] if book else bid
                conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                             (today.isoformat(), sid, bid))
                conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow + 1, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                head = queue_head(conn, bid)
                borrowed_on = _parse_date(record["BorrowTime"])
        except DatabaseError as exc:
            log_error("return_book", str(exc))
            return False, "Return failed because of a database error. No changes were made."
        messages = [f"Return successful! '{title}' was returned by {sid} on {today.isoformat()}."]
        if borrowed_on is not None:
            days = (today - borrowed_on).days
            if days > LOAN_PERIOD_DAYS:
                messages.append(f"Note: the book was returned {days - LOAN_PERIOD_DAYS} day(s) overdue.")
        if head:
            messages.append(f"Reservation notice: user {head} is first in the queue and has been notified.")
            log_system_event("reservation_notify", f"book_id={bid} student_id={head}")
        log_operation("return", actor(), f"student_id={sid} book_id={bid}")
        return True, "\n  ".join(messages)

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, msg = self._validate_ids(sid, bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, f"Identity check failed: student ID '{sid}' is not registered."
                book = fetch_one(conn, "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged "
                                       "FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book '{bid}' does not exist."
                title = book["BookName"]
                record = fetch_one(conn, "SELECT BorrowState, BookingState FROM user_book "
                                         "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record and record["BorrowState"] == 1:
                    return False, f"You already have '{title}' on loan."
                if record and record["BookingState"] > 0:
                    return False, (f"You are already in the reservation queue for '{title}' "
                                   f"(queue number {record['BookingState']}).")
                if book["NumCanBorrow"] > 0:
                    return False, f"'{title}' is currently available. Please borrow it instead of reserving."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, f"The reservation queue for '{title}' is full."
                position = add_to_queue(conn, sid, bid)
        except DatabaseError as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed because of a database error. No changes were made."
        log_operation("reserve", actor(), f"student_id={sid} book_id={bid} queue={position}")
        return True, (f"Reservation successful! You are in the reservation queue for '{title}'.\n"
                      f"  Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (success, message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, msg = self._validate_ids(sid, bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT BookingState, ReturnTime FROM user_book "
                                         "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is None or record["BookingState"] <= 0:
                    return False, f"You have no reservation for book '{bid}'."
                remove_from_queue(conn, sid, bid)
                if record["ReturnTime"] is None:
                    conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ? "
                                 "AND BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NULL",
                                 (sid, bid))
        except DatabaseError as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", actor(), f"student_id={sid} book_id={bid}")
        return True, f"Your reservation for book '{bid}' has been cancelled."

    def get_circulation_history(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a user."""
        sid = _clean(student_id)
        result = {"borrowed": [], "reservations": [], "history": []}
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC", (sid,))
        except DatabaseError:
            return result
        for row in rows:
            if row["BorrowState"] == 1:
                result["borrowed"].append(row)
            elif row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["ReturnTime"]:
                result["history"].append(row)
        return result

    def get_active_loans(self):
        """All currently borrowed books across users."""
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        except DatabaseError:
            return []


borrow_service = BorrowService()
