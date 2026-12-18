"""Circulation service: borrowing, returning and reserving books.

Inventory model:
  NumStorage    - stock quantity; decreases by 1 on borrow, increases by 1 on return.
  NumCanBorrow  - copies available for loan (kept equal to NumStorage for loans).
  NumBookinged  - active reservations; capped by the number of copies on loan.
"""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMIT, DATE_FORMAT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.book_service import book_service
from services.errors import BusinessRuleError
from services.user_service import user_service
from utils.database import DatabaseError, db_manager, fetch_one
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def today_str():
    return date.today().strftime(DATE_FORMAT)


def due_date_of(borrow_time):
    """Return the due date (borrow date + loan period) as YYYY-MM-DD, or None."""
    try:
        start = datetime.strptime(str(borrow_time), DATE_FORMAT).date()
    except ValueError:
        return None
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)


def _is_overdue(borrow_time):
    due = due_date_of(borrow_time)
    return due is not None and today_str() > due


def _operator():
    user = auth_service.current_user
    return user.studentId if user else "system"


class BorrowService:
    """Implements borrowing, returning, reservation queues and circulation queries."""

    # ----- helpers -----------------------------------------------------------
    def _normalize(self, student_id, book_id):
        sid = validator.clean(student_id)
        bid = validator.clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, ""

    def _fail(self, operation, exc):
        log_error(operation, str(exc))
        return False, DB_ERROR_MSG

    @staticmethod
    def _count_loans(conn, student_id):
        row = fetch_one(
            conn,
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,),
        )
        return int(row["c"])

    @staticmethod
    def _count_on_loan(conn, book_id):
        row = fetch_one(
            conn,
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
            (book_id,),
        )
        return int(row["c"])

    @staticmethod
    def _shift_queue(conn, book_id, removed_position):
        """Move reservations behind a removed queue position forward by one."""
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
            (book_id, removed_position),
        )

    @staticmethod
    def _decorate(row):
        item = dict(row)
        borrowed = int(item.get("BorrowState") or 0) == 1
        item["DueDate"] = (due_date_of(item.get("BorrowTime")) or "") if borrowed else ""
        item["Overdue"] = ("Yes" if _is_overdue(item.get("BorrowTime")) else "No") if borrowed else "-"
        return item

    def _safe_query(self, sql, params=()):
        try:
            return [self._decorate(row) for row in db_manager.execute_query(sql, params)]
        except DatabaseError as exc:
            log_error("CIRCULATION_QUERY", str(exc))
            return []

    # ----- commands ----------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        if user_service.get_user_by_id(sid) is None:
            return False, "Student ID not found. Please register first."
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                active = self._count_loans(conn, sid)
                if active >= BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you already hold {active} of {BORROW_LIMIT} allowed books. "
                        "Please return one first."
                    )
                if fetch_one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ) is not None:
                    raise BusinessRuleError("You have already borrowed this book.")
                reservation = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if reservation is not None:
                    if book["NumCanBorrow"] <= 0:
                        raise BusinessRuleError(
                            f"No copy is back on the shelf yet. You are queue number {reservation['BookingState']}."
                        )
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, reservation["RecordId"]),
                    )
                    self._shift_queue(conn, bid, reservation["BookingState"])
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                        (bid,),
                    )
                else:
                    if book["NumCanBorrow"] - book["NumBookinged"] <= 0:
                        raise BusinessRuleError(
                            "Insufficient stock: no copies are available to borrow. You can reserve this book instead."
                        )
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                # Stock quantity and available quantity both decrease by 1.
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("BORROW", exc)
        log_operation("BORROW", _operator(), f"student={sid} book={bid}")
        return True, (
            f"Borrow successful: '{title}' ({bid}). Borrow date: {today}, "
            f"due date: {due_date_of(today)}."
        )

    def return_book(self, student_id, book_id):
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if record is None:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, record["RecordId"]),
                )
                # Stock quantity and available quantity both increase by 1.
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                head = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("RETURN", exc)
        notice = ""
        if head is not None:
            notice = (
                f" Queue notice: student {head['StudentId']} (queue number {head['BookingState']}) "
                "may now borrow this book."
            )
            log_system_event(
                "RESERVATION_NOTICE",
                f"book={bid} student={head['StudentId']} position={head['BookingState']}",
            )
        log_operation("RETURN", _operator(), f"student={sid} book={bid}")
        return True, f"Return successful: '{title}' ({bid}) returned on {today}.{notice}"

    def reserve_book(self, student_id, book_id):
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        if user_service.get_user_by_id(sid) is None:
            return False, "Student ID not found. Please register first."
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                if book["NumCanBorrow"] - book["NumBookinged"] > 0:
                    raise BusinessRuleError(
                        "Copies are currently available. Please borrow the book directly instead of reserving it."
                    )
                on_loan = self._count_on_loan(conn, bid)
                if on_loan <= 0:
                    raise BusinessRuleError("This book has no copies on loan, so it cannot be reserved.")
                if fetch_one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ) is not None:
                    raise BusinessRuleError("You are currently borrowing this book.")
                existing = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is not None:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue (queue number {existing['BookingState']})."
                    )
                if book["NumBookinged"] >= on_loan:
                    raise BusinessRuleError("The reservation queue is full for this book.")
                position_row = fetch_one(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS pos FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                )
                position = int(position_row["pos"])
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
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("RESERVE", exc)
        log_operation("RESERVE", _operator(), f"student={sid} book={bid} queue={position}")
        return True, (
            f"Reservation successful for '{title}' ({bid}). "
            f"Your queue number is {position}."
        )

    def cancel_reservation(self, student_id, book_id):
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if record is None:
                    raise BusinessRuleError("You do not have an active reservation for this book.")
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (record["RecordId"],))
                self._shift_queue(conn, bid, record["BookingState"])
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return self._fail("CANCEL_RESERVATION", exc)
        log_operation("CANCEL_RESERVATION", _operator(), f"student={sid} book={bid}")
        return True, "Reservation cancelled. Remaining queue positions were updated."

    # ----- queries -----------------------------------------------------------
    def get_user_history(self, student_id):
        """Return a dict with 'borrowed', 'reserved' and 'returned' record lists."""
        result = {"borrowed": [], "reserved": [], "returned": []}
        sid = validator.clean(student_id)
        rows = self._safe_query(
            "SELECT u.*, b.BookName FROM user_book u LEFT JOIN book b ON u.BookId = b.BookId "
            "WHERE u.StudentId = ? ORDER BY u.RecordId DESC",
            (sid,),
        )
        for item in rows:
            if int(item.get("BorrowState") or 0) == 1:
                result["borrowed"].append(item)
            elif int(item.get("BookingState") or 0) > 0:
                result["reserved"].append(item)
            else:
                result["returned"].append(item)
        return result

    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None."""
        bid = validator.clean(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        loans = self._safe_query(
            "SELECT * FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime, RecordId",
            (bid,),
        )
        reservations = self._safe_query(
            "SELECT * FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        return {"book": book, "loans": loans, "reservations": reservations}

    def list_active_loans(self):
        return self._safe_query(
            "SELECT u.*, b.BookName FROM user_book u JOIN book b ON u.BookId = b.BookId "
            "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId"
        )

    def list_reservations(self):
        return self._safe_query(
            "SELECT u.*, b.BookName FROM user_book u JOIN book b ON u.BookId = b.BookId "
            "WHERE u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookId, u.BookingState"
        )


borrow_service = BorrowService()
