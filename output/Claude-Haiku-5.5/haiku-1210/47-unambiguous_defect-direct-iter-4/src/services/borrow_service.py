"""Circulation service: borrowing, returning, reservation queue and loan queries."""
from datetime import date, timedelta

from config import settings
from services.user_service import user_service
from utils.database import db_manager
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator

LOAN_SELECT = (
    "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
    "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON b.BookId = ub.BookId"
)
LOAN_SELECT_WITH_NAME = (
    "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
    "ub.BorrowState, ub.BookingState FROM user_book ub "
    "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId"
)


def _parse_date(text):
    try:
        return date.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def _annotate_loan(row):
    """Add DueDate and Overdue fields to a loan row."""
    start = _parse_date(row.get("BorrowTime"))
    due = start + timedelta(days=settings.LOAN_PERIOD_DAYS) if start else None
    row["DueDate"] = due.isoformat() if due else "-"
    row["Overdue"] = "Yes" if due and date.today() > due else "No"
    return row


class BorrowService:
    """Implements borrow, return and reservation rules inside transactions."""

    def _prepare(self, student_id, book_id):
        sid = validator.clean(student_id)
        bid = validator.clean(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            raise BusinessError(message)
        ok, message = validator.validate_book_id(bid)
        if not ok:
            raise BusinessError(message)
        user = user_service.get_user_by_id(sid)
        if user is None:
            raise BusinessError("Identity verification failed: this student ID is not registered.")
        return sid, bid, user

    @staticmethod
    def _limit_for(user) -> int:
        return settings.MAX_BORROW_ADMIN if int(user["IsAdmin"]) == 1 else settings.MAX_BORROW_REGULAR

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        sid = bid = None
        try:
            sid, bid, user = self._prepare(student_id, book_id)
            limit = self._limit_for(user)
            title = ""
            due_text = ""
            active_after = 0
            with db_manager.transaction() as conn:
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,)).fetchone()
                if book is None:
                    raise BusinessError(f"Book '{bid}' does not exist.")
                title = book["BookName"]
                record = conn.execute(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid)).fetchone()
                if record is not None and record["BorrowState"] == 1:
                    raise BusinessError(f"Duplicate borrow: you already have '{title}' on loan.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                if active >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached: {active}/{limit} books on loan. Return a book first.")
                queue_pos = record["BookingState"] if record is not None else 0
                available = book["NumCanBorrow"]
                if queue_pos > 0:
                    if available <= 0:
                        raise BusinessError("Insufficient stock: your reserved copy is not available yet.")
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND BookingState > ?",
                        (bid, queue_pos))
                    conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                elif available - book["NumBookinged"] <= 0:
                    raise BusinessError(
                        "Insufficient stock: no copies are available for loan. You can reserve it instead.")
                today = date.today()
                due_text = (today + timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today.isoformat()))
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), sid, bid))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, TotalBorrows = TotalBorrows + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                active_after = active + 1
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed due to a database error. Please try again."
        log_operation("BORROW", sid, f"book={bid} due={due_text}")
        return True, (f"Borrow successful! '{title}' ({bid}) is due on {due_text}. "
                      f"Books on loan: {active_after}/{limit}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book and restock it. Returns (success, message)."""
        sid = bid = None
        try:
            sid, bid, _ = self._prepare(student_id, book_id)
            title = ""
            next_student = None
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT BorrowState, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid)).fetchone()
                if record is None or record["BorrowState"] != 1:
                    raise BusinessError("You have not borrowed this book, so it cannot be returned.")
                borrow_day = _parse_date(record["BorrowTime"])
                today = date.today()
                if borrow_day is not None and today < borrow_day:
                    raise BusinessError("Return date cannot be earlier than the borrow date.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                book = conn.execute(
                    "SELECT BookName, NumBookinged FROM book WHERE BookId = ?", (bid,)).fetchone()
                title = book["BookName"]
                if book["NumBookinged"] > 0:
                    nxt = conn.execute(
                        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1",
                        (bid,)).fetchone()
                    next_student = nxt["StudentId"] if nxt else None
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed due to a database error. Please try again."
        log_operation("RETURN", sid, f"book={bid}")
        message = f"Return successful! '{title}' ({bid}) has been returned."
        if next_student:
            message += (f" Notification: the next reader in the reservation queue "
                        f"(Student ID {next_student}) can now borrow this book.")
            log_operation("RESERVATION_NOTICE", next_student, f"book={bid} available")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an unavailable book. Returns (success, message)."""
        sid = bid = None
        try:
            sid, bid, _ = self._prepare(student_id, book_id)
            title = ""
            position = 0
            with db_manager.transaction() as conn:
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,)).fetchone()
                if book is None:
                    raise BusinessError(f"Book '{bid}' does not exist.")
                title = book["BookName"]
                record = conn.execute(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid)).fetchone()
                if record is not None and record["BorrowState"] == 1:
                    raise BusinessError("You already have this book on loan; no reservation is needed.")
                if record is not None and record["BookingState"] > 0:
                    raise BusinessError(
                        f"You are already in the reservation queue at position {record['BookingState']}.")
                if book["NumCanBorrow"] - book["NumBookinged"] > 0:
                    raise BusinessError("The book is currently available. Please borrow it directly.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError("The reservation queue for this book is full.")
                position = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ?",
                    (bid,)).fetchone()["m"] + 1
                today = date.today().isoformat()
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position))
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, (f"Reservation successful for '{title}' ({bid}). "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (success, message)."""
        sid = bid = None
        try:
            sid, bid, _ = self._prepare(student_id, book_id)
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid)).fetchone()
                if record is None or record["BookingState"] <= 0 or record["BorrowState"] == 1:
                    raise BusinessError("You do not have a reservation for this book.")
                position = record["BookingState"]
                conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ?", (bid, position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed due to a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid} queue={position}")
        return True, f"Your reservation for book {bid} has been cancelled."

    def _query_annotated(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [_annotate_loan(row) for row in rows]

    def get_user_circulation(self, student_id):
        """Return {'current', 'history', 'reservations'} lists for a user."""
        result = {"current": [], "history": [], "reservations": []}
        sid = validator.clean(student_id)
        if not sid:
            return result
        try:
            rows = db_manager.execute_query(
                LOAN_SELECT + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId", (sid,))
        except DatabaseError:
            return result
        for row in rows:
            if row["BorrowState"] == 1:
                result["current"].append(_annotate_loan(row))
            elif row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["ReturnTime"]:
                result["history"].append(row)
        return result

    def get_book_circulation(self, book_id):
        """Return current borrowers and the reservation queue for a book."""
        bid = validator.clean(book_id)
        borrowers = self._query_annotated(
            LOAN_SELECT_WITH_NAME + " WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,))
        try:
            queue = db_manager.execute_query(
                LOAN_SELECT_WITH_NAME + " WHERE ub.BookId = ? AND ub.BookingState > 0 "
                "ORDER BY ub.BookingState", (bid,))
        except DatabaseError:
            queue = []
        return {"borrowers": borrowers, "queue": queue}

    def get_all_active_loans(self):
        return self._query_annotated(
            LOAN_SELECT_WITH_NAME + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.BookId")

    def get_overdue_loans(self):
        return [row for row in self.get_all_active_loans() if row["Overdue"] == "Yes"]

    def get_all_reservations(self):
        try:
            return db_manager.execute_query(
                LOAN_SELECT_WITH_NAME + " WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")
        except DatabaseError:
            return []

    def count_active_loans(self) -> int:
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"])
        except DatabaseError as exc:
            log_error("COUNT_LOANS", str(exc))
            return 0

    def count_reservations(self) -> int:
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")[0]["c"])
        except DatabaseError as exc:
            log_error("COUNT_RESERVATIONS", str(exc))
            return 0


borrow_service = BorrowService()
