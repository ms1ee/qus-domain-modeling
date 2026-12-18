"""Circulation service: borrowing, returning, reserving and circulation queries."""

from datetime import date, timedelta

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_COPIES_PER_USER_PER_BOOK,
    MAX_RESERVATIONS_PER_BOOK,
)
from models.borrow_record import BorrowRecord
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import clean_text, validator


class BorrowService:
    """All circulation business rules. Each write runs inside a transaction."""

    @staticmethod
    def _validate_ids(student_id, book_id) -> tuple[str, str, str]:
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return "", "", message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return "", "", message
        return sid, bid, ""

    def _fetch_records(self, where: str = "", params=()) -> list[BorrowRecord]:
        sql = ("SELECT ub.*, b.BookName AS BookName FROM user_book ub "
               "LEFT JOIN book b ON ub.BookId = b.BookId " + where + " ORDER BY ub.RecordId DESC")
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [BorrowRecord.from_row(row) for row in rows]

    # ----- Borrowing -------------------------------------------------------
    def _borrow_in_transaction(self, conn, sid: str, bid: str) -> tuple[bool, str]:
        user = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
        if user is None:
            return False, f"Student ID '{sid}' is not registered."
        book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        title = book["BookName"]
        if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
            return False, f"Insufficient stock: '{title}' has no copies available. You can reserve it instead."
        same_book = conn.execute(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid),
        ).fetchone()["c"]
        if same_book >= MAX_COPIES_PER_USER_PER_BOOK:
            return False, (f"'{title}' has already been borrowed by the current user "
                           "and cannot be borrowed again until it is returned.")
        limit = MAX_BORROW_ADMIN if user["IsAdmin"] else MAX_BORROW_REGULAR
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        ).fetchone()["c"]
        if total >= limit:
            return False, (f"Borrowing limit reached: you may hold at most {limit} books. "
                           "Please return some books first.")
        today = date.today()
        conn.execute(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 1, 0)",
            (sid, bid, today.isoformat()),
        )
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        return True, (f"Borrowing successful: '{title}' (ID: {bid}). "
                      f"Borrow date: {today.isoformat()}. Due date: {due.isoformat()}.")

    def borrow_book(self, student_id, book_id) -> tuple[bool, str]:
        # PRD 4.1.2: unauthenticated users cannot access borrowing.
        if not auth_service.is_logged_in():
            return False, "Authentication required: please log in before borrowing books."
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                ok, message = self._borrow_in_transaction(conn, sid, bid)
        except DatabaseError:
            return False, "Borrowing failed due to a database error. The operation was rolled back."
        if ok:
            log_operation("BORROW", sid, f"book_id={bid}, actor={auth_service.current_actor()}")
        return ok, message

    # ----- Returning -------------------------------------------------------
    def _return_in_transaction(self, conn, sid: str, bid: str):
        record = conn.execute(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
            "ORDER BY RecordId LIMIT 1",
            (sid, bid),
        ).fetchone()
        if record is None:
            return False, "No active loan of this book was found for this student ID.", None
        book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
        title = book["BookName"] if book else bid
        today = date.today()
        borrowed_on = date.fromisoformat(str(record["BorrowTime"])[:10])
        conn.execute(
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE RecordId = ?",
            (today.isoformat(), record["RecordId"]),
        )
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        message = f"Return successful: '{title}' (ID: {bid}). Return date: {today.isoformat()}."
        late_days = (today - borrowed_on).days - LOAN_PERIOD_DAYS
        if late_days > 0:
            message += f" The book was returned {late_days} day(s) after the due date."
        notified = None
        head = conn.execute(
            "SELECT * FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState LIMIT 1",
            (bid,),
        ).fetchone()
        if head is not None:
            notified = head["StudentId"]
            conn.execute(
                "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                (head["RecordId"],),
            )
            conn.execute(
                "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > 0",
                (bid,),
            )
            conn.execute(
                "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                "WHERE BookId = ?",
                (bid,),
            )
            message += (f" Reservation notice: student {notified} (queue #1) has been notified "
                        "that the book is available for pickup.")
        return True, message, notified

    def return_book(self, student_id, book_id) -> tuple[bool, str]:
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                ok, message, notified = self._return_in_transaction(conn, sid, bid)
        except DatabaseError:
            return False, "Return failed due to a database error. The operation was rolled back."
        if ok:
            log_operation("RETURN", sid, f"book_id={bid}, actor={auth_service.current_actor()}")
            if notified:
                log_system_event("RESERVATION_NOTIFY", f"book_id={bid}, student_id={notified}")
        return ok, message

    # ----- Reserving -------------------------------------------------------
    def _reserve_in_transaction(self, conn, sid: str, bid: str) -> tuple[bool, str]:
        user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
        if user is None:
            return False, f"Student ID '{sid}' is not registered."
        book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        title = book["BookName"]
        if book["NumStorage"] > 0 and book["NumCanBorrow"] > 0:
            return False, f"'{title}' is currently available. Please borrow it directly instead of reserving."
        existing = conn.execute(
            "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
            (sid, bid),
        ).fetchone()
        if existing is not None:
            return False, (f"You are already in the reservation queue for '{title}' "
                           f"(queue number {existing['BookingState']}).")
        if book["NumBookinged"] >= MAX_RESERVATIONS_PER_BOOK:
            return False, f"The reservation queue for '{title}' is full."
        queue_number = book["NumBookinged"] + 1
        conn.execute(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 0, ?)",
            (sid, bid, date.today().isoformat(), queue_number),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        return True, (f"Reservation successful for '{title}'. Your queue number is {queue_number}. "
                      "You will be notified when a copy is returned.")

    def reserve_book(self, student_id, book_id) -> tuple[bool, str]:
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                ok, message = self._reserve_in_transaction(conn, sid, bid)
        except DatabaseError:
            return False, "Reservation failed due to a database error. The operation was rolled back."
        if ok:
            log_operation("RESERVE", sid, f"book_id={bid}, actor={auth_service.current_actor()}")
        return ok, message

    # ----- Queries ---------------------------------------------------------
    def get_user_history(self, student_id) -> dict:
        sid = clean_text(student_id)
        records = self._fetch_records("WHERE ub.StudentId = ?", (sid,))
        result = {"current_loans": [], "reservations": [], "past_records": []}
        for record in records:
            if record.borrowState:
                result["current_loans"].append(record)
            elif record.bookingState > 0:
                result["reservations"].append(record)
            else:
                result["past_records"].append(record)
        return result

    def get_active_loans(self) -> list[BorrowRecord]:
        return self._fetch_records("WHERE ub.BorrowState = 1")

    def get_active_reservations(self) -> list[BorrowRecord]:
        return self._fetch_records("WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")

    def count_active_loans(self) -> int:
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"])
        except DatabaseError:
            return 0

    def count_active_reservations(self) -> int:
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")[0]["c"])
        except DatabaseError:
            return 0

    def get_book_status(self, book_id) -> dict | None:
        bid = clean_text(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        records = self._fetch_records("WHERE ub.BookId = ?", (bid,))
        loans = [r for r in records if r.borrowState]
        reservations = sorted((r for r in records if r.bookingState > 0), key=lambda r: r.bookingState)
        return {"book": book, "loans": loans, "reservations": reservations}


borrow_service = BorrowService()
