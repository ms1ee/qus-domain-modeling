"""Circulation service: borrowing, returning, reserving and circulation queries."""

from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service, current_operator
from services.book_service import book_service
from utils.database import DB_ERROR_MESSAGE, BusinessRuleError, db_manager, safe_operation
from utils.logger import log_operation
from utils.validators import validator

_LOAN_SELECT = """
SELECT ur.BookId AS book_id,
       b.BookName AS book_name,
       ur.StudentId AS student_id,
       u.Name AS user_name,
       ur.BorrowTime AS borrow_time,
       ur.ReturnTime AS return_time,
       ur.BookingState AS queue_no
FROM user_book ur
JOIN book b ON b.BookId = ur.BookId
JOIN user u ON u.StudentId = ur.StudentId
"""


def calculate_due_date(borrow_date) -> str | None:
    try:
        start = datetime.strptime(str(borrow_date)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_date, today: date | None = None) -> bool:
    due = calculate_due_date(borrow_date)
    if due is None:
        return False
    current = (today or date.today()).isoformat()
    return current > due


def _clean_ids(student_id, book_id) -> tuple[str, str]:
    sid = str(student_id or "").strip()
    bid = str(book_id or "").strip()
    ok, msg = validator.validate_student_id(sid)
    if not ok:
        raise BusinessRuleError(msg)
    ok, msg = validator.validate_book_id(bid)
    if not ok:
        raise BusinessRuleError(msg)
    return sid, bid


def _annotate(rows: list[dict]) -> list[dict]:
    for row in rows:
        row["due_date"] = calculate_due_date(row.get("borrow_time"))
        row["overdue"] = is_overdue(row.get("borrow_time"))
    return rows


class BorrowService:
    @staticmethod
    def _remove_reservation(conn, sid: str, bid: str) -> bool:
        """Cancel the student's pending reservation for the book and renumber the queue."""
        row = conn.execute(
            "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0 AND ReturnTime IS NULL",
            (sid, bid),
        ).fetchone()
        if row is None:
            return False
        conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ? AND ReturnTime IS NULL",
            (bid, row["BookingState"]),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
            "WHERE BookId = ?",
            (bid,),
        )
        return True

    @safe_operation("borrow_book", (False, DB_ERROR_MESSAGE))
    def borrow_book(self, student_id, book_id) -> tuple[bool, str]:
        current = auth_service.current_user
        if current is None:
            return False, "Please log in before borrowing books."
        sid, bid = _clean_ids(student_id, book_id)
        if current.student_id != sid and not current.admin:
            return False, "You can only borrow books for your own account."
        today = date.today().isoformat()
        with db_manager.transaction() as conn:
            user = conn.execute("SELECT Name FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                raise BusinessRuleError(f"Student ID '{sid}' does not exist.")
            book = conn.execute(
                "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
            ).fetchone()
            if book is None:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            already = conn.execute(
                "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                (sid, bid),
            ).fetchone()
            if already is not None:
                raise BusinessRuleError("You have already borrowed this book and have not returned it yet.")
            active = int(conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
            ).fetchone()["c"])
            if active >= MAX_BORROW_LIMIT:
                raise BusinessRuleError(
                    f"Borrowing limit reached: you may borrow at most {MAX_BORROW_LIMIT} books. "
                    "Please return a book first."
                )
            available = int(book["NumCanBorrow"] or 0)
            title = book["BookName"]
            if available <= 0:
                raise BusinessRuleError(
                    f"No copies of '{title}' are available. You can reserve it to join the waiting queue."
                )
            converted = self._remove_reservation(conn, sid, bid)
            cursor = conn.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND NumCanBorrow > 0",
                (bid,),
            )
            if cursor.rowcount != 1:
                raise BusinessRuleError("Stock changed during the request. Please try again.")
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, today),
            )
        due = calculate_due_date(today)
        log_operation("BORROW", current_operator(), f"student={sid} book={bid}")
        extra = " Your earlier reservation for this book was fulfilled." if converted else ""
        return True, (
            f"Borrowed '{title}' successfully. Borrow date: {today}. Due date: {due}. "
            f"Copies left available: {available - 1}.{extra}"
        )

    @safe_operation("return_book", (False, DB_ERROR_MESSAGE))
    def return_book(self, student_id, book_id) -> tuple[bool, str]:
        sid, bid = _clean_ids(student_id, book_id)
        today = date.today().isoformat()
        with db_manager.transaction() as conn:
            record = conn.execute(
                "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 1 ORDER BY RecordId LIMIT 1",
                (sid, bid),
            ).fetchone()
            if record is None:
                raise BusinessRuleError("You have no active loan for this book.")
            borrow_date = record["BorrowTime"]
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE RecordId = ?",
                (today, record["RecordId"]),
            )
            conn.execute(
                "UPDATE book SET NumCanBorrow = CASE WHEN NumCanBorrow + 1 > NumStorage "
                "THEN NumStorage ELSE NumCanBorrow + 1 END, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?",
                (bid,),
            )
            title_row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            title = title_row["BookName"] if title_row else bid
            next_row = conn.execute(
                "SELECT ur.StudentId AS student_id, u.Name AS name FROM user_book ur "
                "JOIN user u ON u.StudentId = ur.StudentId "
                "WHERE ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 "
                "AND ur.ReturnTime IS NULL ORDER BY ur.BookingState LIMIT 1",
                (bid,),
            ).fetchone()
        message = f"'{title}' was returned successfully on {today}."
        if is_overdue(borrow_date):
            message += " Note: the book was returned after its due date."
        if next_row is not None:
            message += (
                f" Reservation notice: {next_row['name']} ({next_row['student_id']}) "
                "is first in the queue for this book."
            )
        log_operation("RETURN", current_operator(), f"student={sid} book={bid}")
        return True, message

    @safe_operation("reserve_book", (False, DB_ERROR_MESSAGE))
    def reserve_book(self, student_id, book_id) -> tuple[bool, str]:
        sid, bid = _clean_ids(student_id, book_id)
        today = date.today().isoformat()
        with db_manager.transaction() as conn:
            if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                raise BusinessRuleError(f"Student ID '{sid}' does not exist.")
            book = conn.execute(
                "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                (bid,),
            ).fetchone()
            if book is None:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            title = book["BookName"]
            if int(book["NumCanBorrow"] or 0) > 0:
                raise BusinessRuleError(f"Copies of '{title}' are currently available. Please borrow it directly.")
            if int(book["NumStorage"] or 0) <= 0:
                raise BusinessRuleError("This book has no registered copies, so it cannot be reserved.")
            existing = conn.execute(
                "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND (BorrowState = 1 "
                "OR (BookingState > 0 AND ReturnTime IS NULL))",
                (sid, bid),
            ).fetchone()
            if existing is not None:
                raise BusinessRuleError("You already have an active loan or reservation for this book.")
            if int(book["NumBookinged"] or 0) >= int(book["NumStorage"]):
                raise BusinessRuleError("The reservation queue for this book is full.")
            queue_no = int(conn.execute(
                "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ? "
                "AND BorrowState = 0 AND BookingState > 0 AND ReturnTime IS NULL",
                (bid,),
            ).fetchone()["m"]) + 1
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, today, queue_no),
            )
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
        log_operation("RESERVE", current_operator(), f"student={sid} book={bid} queue={queue_no}")
        return True, f"Reservation successful for '{title}'. Your queue number: {queue_no}."

    @safe_operation("cancel_reservation", (False, DB_ERROR_MESSAGE))
    def cancel_reservation(self, student_id, book_id) -> tuple[bool, str]:
        sid, bid = _clean_ids(student_id, book_id)
        with db_manager.transaction() as conn:
            if not self._remove_reservation(conn, sid, bid):
                raise BusinessRuleError("You have no active reservation for this book.")
        log_operation("CANCEL_RESERVATION", current_operator(), f"student={sid} book={bid}")
        return True, "Your reservation has been cancelled."

    def get_active_loans(self, student_id) -> list[dict]:
        rows = db_manager.execute_query(
            _LOAN_SELECT + " WHERE ur.StudentId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId",
            (str(student_id or "").strip(),),
        )
        return _annotate(rows)

    def get_active_reservations(self, student_id) -> list[dict]:
        return db_manager.execute_query(
            _LOAN_SELECT + " WHERE ur.StudentId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 "
            "AND ur.ReturnTime IS NULL ORDER BY ur.BookId, ur.BookingState",
            (str(student_id or "").strip(),),
        )

    def get_history(self, student_id) -> list[dict]:
        return db_manager.execute_query(
            _LOAN_SELECT + " WHERE ur.StudentId = ? AND ur.BorrowState = 0 AND ur.ReturnTime IS NOT NULL "
            "ORDER BY ur.ReturnTime DESC, ur.RecordId DESC",
            (str(student_id or "").strip(),),
        )

    def get_all_active_loans(self) -> list[dict]:
        rows = db_manager.execute_query(
            _LOAN_SELECT + " WHERE ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId"
        )
        return _annotate(rows)

    def get_overdue_loans(self) -> list[dict]:
        return [row for row in self.get_all_active_loans() if row["overdue"]]

    def get_all_reservations(self) -> list[dict]:
        return db_manager.execute_query(
            _LOAN_SELECT + " WHERE ur.BorrowState = 0 AND ur.BookingState > 0 AND ur.ReturnTime IS NULL "
            "ORDER BY ur.BookId, ur.BookingState"
        )

    def get_book_circulation_status(self, book_id) -> dict:
        bid = str(book_id or "").strip()
        book = book_service.get_book_by_id(bid)
        borrowers = db_manager.execute_query(
            _LOAN_SELECT + " WHERE ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime",
            (bid,),
        )
        queue = db_manager.execute_query(
            _LOAN_SELECT + " WHERE ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 "
            "AND ur.ReturnTime IS NULL ORDER BY ur.BookingState",
            (bid,),
        )
        return {"book": book, "borrowers": _annotate(borrowers), "queue": queue}


borrow_service = BorrowService()
