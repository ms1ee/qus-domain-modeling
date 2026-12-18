"""Circulation service: borrowing, returning, reservation queues and loan queries."""

from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import current_actor
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "The operation failed due to a database error. No changes were made."


def _text(value):
    return "" if value is None else str(value).strip()


def _parse_date(value):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return date.today()


class BorrowService:
    """Business rules for loans (``user_book`` rows with BorrowState = 1) and reservations."""

    def __init__(self):
        self.max_borrow_limit = MAX_BORROW_LIMIT
        self.loan_period_days = LOAN_PERIOD_DAYS

    def set_loan_period(self, days):
        try:
            days = int(days)
        except (TypeError, ValueError):
            return False
        if days <= 0:
            return False
        self.loan_period_days = days
        return True

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _check_ids(student_id, book_id):
        sid = _text(student_id)
        bid = _text(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, ""

    @staticmethod
    def _renumber_queue(tx, book_id):
        rows = tx.query(
            "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState, RecordId", (book_id,))
        for position, row in enumerate(rows, start=1):
            tx.update("UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                      (position, row["RecordId"]))

    def _annotate(self, rows):
        today = date.today()
        result = []
        for row in rows:
            item = dict(row)
            due = _parse_date(item.get("BorrowTime")) + timedelta(days=self.loan_period_days)
            item["DueDate"] = due.isoformat()
            item["Status"] = "OVERDUE" if today > due else "BORROWED"
            result.append(item)
        return result

    # --------------------------------------------------------- borrowing
    def borrow_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error

        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "Student ID not found. Please register first."

                books = tx.query("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book ID '{bid}' was not found."
                book = books[0]
                title = book["BookName"]

                if tx.scalar("SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                             "AND BorrowState = 1", (sid, bid)):
                    return False, "You already have this book on loan."

                active = int(tx.scalar(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)) or 0)
                if active >= self.max_borrow_limit:
                    return False, (f"Borrowing limit reached: you may hold at most "
                                   f"{self.max_borrow_limit} books. Return a book first.")

                if int(book["NumCanBorrow"] or 0) <= 0:
                    return False, (f"Insufficient stock: '{title}' has no copies available. "
                                   "You can reserve it instead.")

                # Replace the user's own reservation for this book, if any.
                own = tx.query("SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                               "AND BookingState > 0", (sid, bid))
                if own:
                    tx.update("DELETE FROM user_book WHERE RecordId = ?", (own[0]["RecordId"],))
                    tx.update("UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 "
                              "THEN NumBookinged - 1 ELSE 0 END WHERE BookId = ?", (bid,))
                    self._renumber_queue(tx, bid)

                today = date.today()
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today.isoformat()),
                )
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE

        due = today + timedelta(days=self.loan_period_days)
        log_operation("BORROW", sid, f"book {bid} borrowed")
        return True, (f"Borrow successful! '{title}' (Book ID: {bid}) borrowed on "
                      f"{today.isoformat()}. Due date: {due.isoformat()}.")

    # ---------------------------------------------------------- returning
    def return_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error

        try:
            with db_manager.transaction() as tx:
                loans = tx.query(
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY RecordId LIMIT 1", (sid, bid))
                if not loans:
                    return False, "No active loan for this book was found under this account."

                books = tx.query("SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book ID '{bid}' was not found."
                title = books[0]["BookName"]

                today = date.today()
                borrow_date = _parse_date(loans[0]["BorrowTime"])
                overdue = (today - borrow_date).days > self.loan_period_days

                tx.update(
                    "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today.isoformat(), loans[0]["RecordId"]),
                )
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )

                notice = ""
                queue = tx.query(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1", (bid,))
                if queue:
                    next_user = queue[0]
                    tx.update("DELETE FROM user_book WHERE RecordId = ?", (next_user["RecordId"],))
                    tx.update("UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 "
                              "THEN NumBookinged - 1 ELSE 0 END WHERE BookId = ?", (bid,))
                    self._renumber_queue(tx, bid)
                    notice = (f" Next in queue: student {next_user['StudentId']} has been "
                              "notified that the book is available.")
                    log_operation("RESERVATION_NOTIFY", next_user["StudentId"],
                                  f"book {bid} available for reservation holder")
        except DatabaseError:
            return False, DB_ERROR_MESSAGE

        log_operation("RETURN", sid, f"book {bid} returned")
        late_text = " The book was returned after the loan period (overdue)." if overdue else ""
        return True, (f"Return successful! '{title}' (Book ID: {bid}) returned on "
                      f"{today.isoformat()}.{late_text}{notice}")

    # -------------------------------------------------------- reservations
    def reserve_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error

        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "Student ID not found. Please register first."
                books = tx.query("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book ID '{bid}' was not found."
                title = books[0]["BookName"]

                if int(books[0]["NumCanBorrow"] or 0) > 0:
                    return False, ("Copies are currently available. Please borrow the book "
                                   "directly instead of reserving it.")

                if tx.scalar("SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                             "AND BorrowState = 1", (sid, bid)):
                    return False, "You already have this book on loan."

                existing = tx.query(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0", (sid, bid))
                if existing:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {existing[0]['BookingState']}).")

                borrowed_copies = int(tx.scalar(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)) or 0)
                queued = int(tx.scalar(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)) or 0)

                if borrowed_copies == 0:
                    return False, "No copies of this book are on loan, so it cannot be reserved."
                if queued >= borrowed_copies:
                    return False, (f"The reservation queue is full ({queued} reservation(s) "
                                   f"for {borrowed_copies} copies on loan).")

                position = queued + 1
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, date.today().isoformat(), position),
                )
                tx.update("UPDATE book SET NumBookinged = NumBookinged + 1, "
                          "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE

        log_operation("RESERVE", sid, f"book {bid} reserved at queue {position}")
        return True, (f"Reservation successful! '{title}' (Book ID: {bid}). "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0", (sid, bid))
                if not rows:
                    return False, "No reservation was found for this book under this account."
                tx.update("DELETE FROM user_book WHERE RecordId = ?", (rows[0]["RecordId"],))
                tx.update("UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 "
                          "THEN NumBookinged - 1 ELSE 0 END WHERE BookId = ?", (bid,))
                self._renumber_queue(tx, bid)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVATION_CANCEL", sid, f"reservation for book {bid} cancelled")
        return True, "Your reservation has been cancelled."

    # ------------------------------------------------------------ queries
    def get_user_circulation(self, student_id):
        """Return a user's current loans, reservations and past returns."""
        sid = _text(student_id)
        empty = {"borrowed": [], "reservations": [], "history": []}
        try:
            rows = db_manager.execute_query(
                "SELECT u.RecordId, u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, "
                "u.BorrowState, u.BookingState FROM user_book u "
                "LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? ORDER BY u.RecordId DESC", (sid,))
        except DatabaseError:
            return empty

        borrowed = [r for r in rows if int(r["BorrowState"] or 0) == 1]
        reservations = sorted(
            [r for r in rows if int(r["BorrowState"] or 0) == 0 and int(r["BookingState"] or 0) > 0],
            key=lambda r: int(r["BookingState"]))
        history = [r for r in rows if int(r["BorrowState"] or 0) == 0
                   and int(r["BookingState"] or 0) == 0 and r["ReturnTime"]]
        return {
            "borrowed": self._annotate(borrowed),
            "reservations": reservations,
            "history": history,
        }

    def list_active_loans(self):
        """All current loans with due dates and status (BORROWED / OVERDUE)."""
        try:
            rows = db_manager.execute_query(
                "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
                "LEFT JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 "
                "ORDER BY u.BorrowTime, u.RecordId")
        except DatabaseError:
            return []
        return self._annotate(rows)

    def get_overdue_loans(self):
        return [row for row in self.list_active_loans() if row["Status"] == "OVERDUE"]

    def list_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT u.StudentId, u.BookId, b.BookName, u.BookingState AS QueueNo, "
                "u.BorrowTime AS RequestDate FROM user_book u "
                "LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookId, u.BookingState")
        except DatabaseError:
            return []

    def get_active_loans_count(self):
        try:
            return int(db_manager.scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1") or 0)
        except DatabaseError:
            return 0

    def get_reservation_count(self):
        try:
            return int(db_manager.scalar(
                "SELECT COUNT(*) FROM user_book WHERE BookingState > 0") or 0)
        except DatabaseError:
            return 0


borrow_service = BorrowService()
