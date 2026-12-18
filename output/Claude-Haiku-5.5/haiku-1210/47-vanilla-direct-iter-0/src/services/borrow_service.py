"""Circulation service: borrowing, returning, reservations and circulation queries."""

from datetime import date, datetime, timedelta
from typing import Optional, Tuple

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.common import actor_id, clean
from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.logger import log_operation

ACTION_BORROW = "BORROW"
ACTION_RETURN = "RETURN"
ACTION_RESERVE = "RESERVE"
ACTION_CANCEL_RESERVE = "CANCEL_RESERVE"


def _parse_date(text) -> Optional[date]:
    if not text:
        return None
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _with_due(row: dict) -> dict:
    """Add DueDate and Overdue fields to a user_book row (dict)."""
    item = dict(row)
    borrowed = _parse_date(row.get("BorrowTime"))
    due = borrowed + timedelta(days=LOAN_PERIOD_DAYS) if borrowed else None
    item["DueDate"] = due.isoformat() if due else ""
    item["Overdue"] = bool(row.get("BorrowState") == 1 and due and date.today() > due)
    return item


class BorrowService:
    """Implements borrow, return and reservation business rules inside transactions."""

    # ----- helpers -----
    @staticmethod
    def _session_error(student_id, allow_admin: bool = False) -> Optional[str]:
        current = auth_service.current_user
        if current is None:
            return "Authentication required: please log in before using circulation functions."
        if not student_id:
            return "Student ID cannot be empty."
        if current["StudentId"] != student_id and not (allow_admin and auth_service.is_admin()):
            return "You can only manage circulation for your own account."
        return None

    @staticmethod
    def _limit_for(user: dict) -> int:
        return BORROW_LIMITS["admin"] if int(user.get("IsAdmin") or 0) == 1 else BORROW_LIMITS["user"]

    @staticmethod
    def _fetch_user(conn, student_id) -> dict:
        rows = db_manager.query_on(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            raise TransactionAbort("User account not found.")
        return rows[0]

    @staticmethod
    def _fetch_book(conn, book_id) -> dict:
        rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
        if not rows:
            raise TransactionAbort(f"Book '{book_id}' not found.")
        return rows[0]

    @staticmethod
    def _fetch_record(conn, student_id, book_id) -> Optional[dict]:
        rows = db_manager.query_on(
            conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
        )
        return rows[0] if rows else None

    @staticmethod
    def _active_count(conn, student_id) -> int:
        return db_manager.query_on(
            conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        )[0]["cnt"]

    @staticmethod
    def _record_event(conn, student_id, book_id, action) -> None:
        db_manager.update_on(
            conn,
            "INSERT INTO borrow_history (StudentId, BookId, Action) VALUES (?, ?, ?)",
            (student_id, book_id, action),
        )

    @staticmethod
    def _remove_reservation(conn, student_id, book_id, position: int) -> None:
        """Clear a reservation and move later queue positions forward by one."""
        db_manager.update_on(
            conn,
            "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        )
        db_manager.update_on(
            conn,
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BookingState > ?",
            (book_id, position),
        )
        db_manager.update_on(
            conn,
            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )

    # ----- circulation operations -----
    def borrow_book(self, student_id, book_id) -> Tuple[bool, str]:
        student_id = clean(student_id)
        book_id = clean(book_id)
        error = self._session_error(student_id)
        if error:
            return False, error
        if not book_id:
            return False, "Book ID cannot be empty."
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                user = self._fetch_user(conn, student_id)
                book = self._fetch_book(conn, book_id)
                record = self._fetch_record(conn, student_id, book_id)
                if record and record["BorrowState"] == 1:
                    raise TransactionAbort("You have already borrowed this book. The same book cannot be borrowed twice.")
                limit = self._limit_for(user)
                if self._active_count(conn, student_id) >= limit:
                    raise TransactionAbort(f"Borrowing limit reached: you may hold at most {limit} books at a time.")
                if book["NumCanBorrow"] <= 0:
                    raise TransactionAbort(f"'{book['BookName']}' is out of stock. You can reserve it instead.")
                if record and record["BookingState"] > 0:
                    self._remove_reservation(conn, student_id, book_id, record["BookingState"])
                if record:
                    db_manager.update_on(
                        conn,
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), student_id, book_id),
                    )
                else:
                    db_manager.update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today.isoformat()),
                    )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                self._record_event(conn, student_id, book_id, ACTION_BORROW)
                title = book["BookName"]
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BOOK_BORROW", student_id, f"Borrowed book {book_id}")
        return True, (f"Book '{title}' borrowed successfully. Borrow date: {today.isoformat()}, "
                      f"due date: {due.isoformat()}.")

    def return_book(self, student_id, book_id) -> Tuple[bool, str]:
        student_id = clean(student_id)
        book_id = clean(book_id)
        error = self._session_error(student_id, allow_admin=True)
        if error:
            return False, error
        if not book_id:
            return False, "Book ID cannot be empty."
        today = date.today()
        next_student = None
        try:
            with db_manager.transaction() as conn:
                book = self._fetch_book(conn, book_id)
                record = self._fetch_record(conn, student_id, book_id)
                if record is None or record["BorrowState"] != 1:
                    raise TransactionAbort("No active loan of this book was found for this user.")
                due = _parse_date(record["BorrowTime"])
                due = due + timedelta(days=LOAN_PERIOD_DAYS) if due else None
                db_manager.update_on(
                    conn,
                    "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), student_id, book_id),
                )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                self._record_event(conn, student_id, book_id, ACTION_RETURN)
                queue = db_manager.query_on(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (book_id,),
                )
                next_student = queue[0]["StudentId"] if queue else None
                title = book["BookName"]
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        message = f"Book '{title}' returned successfully on {today.isoformat()}."
        if due and today > due:
            message += " Note: this book was returned after its due date."
        if next_student:
            message += f" Reservation notice: student {next_student} is next in the queue for this book."
            log_operation("RESERVATION_NOTICE", next_student, f"Book {book_id} is available for pickup")
        log_operation("BOOK_RETURN", student_id, f"Returned book {book_id}")
        return True, message

    def reserve_book(self, student_id, book_id) -> Tuple[bool, str]:
        student_id = clean(student_id)
        book_id = clean(book_id)
        error = self._session_error(student_id)
        if error:
            return False, error
        if not book_id:
            return False, "Book ID cannot be empty."
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                self._fetch_user(conn, student_id)
                book = self._fetch_book(conn, book_id)
                record = self._fetch_record(conn, student_id, book_id)
                if record and record["BorrowState"] == 1:
                    raise TransactionAbort("You have already borrowed this book.")
                if record and record["BookingState"] > 0:
                    raise TransactionAbort(
                        f"You are already in the reservation queue (queue number {record['BookingState']})."
                    )
                if book["NumCanBorrow"] > 0:
                    raise TransactionAbort("This book is currently available. Please borrow it directly.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise TransactionAbort("The reservation queue is full (reservations are limited to the stock quantity).")
                queue_number = book["NumBookinged"] + 1
                if record:
                    db_manager.update_on(
                        conn,
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), queue_number, student_id, book_id),
                    )
                else:
                    db_manager.update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, today.isoformat(), queue_number),
                    )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                self._record_event(conn, student_id, book_id, ACTION_RESERVE)
                title = book["BookName"]
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_RESERVE", student_id, f"Reserved book {book_id} at queue {queue_number}")
        return True, (f"Reservation successful for '{title}'. "
                      f"Your queue number is {queue_number}.")

    def cancel_reservation(self, student_id, book_id) -> Tuple[bool, str]:
        student_id = clean(student_id)
        book_id = clean(book_id)
        error = self._session_error(student_id, allow_admin=True)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                book = self._fetch_book(conn, book_id)
                record = self._fetch_record(conn, student_id, book_id)
                if record is None or record["BookingState"] <= 0:
                    raise TransactionAbort("You do not have an active reservation for this book.")
                self._remove_reservation(conn, student_id, book_id, record["BookingState"])
                self._record_event(conn, student_id, book_id, ACTION_CANCEL_RESERVE)
                title = book["BookName"]
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE_CANCEL", student_id, f"Cancelled reservation for {book_id}")
        return True, f"Reservation for '{title}' has been cancelled."

    # ----- queries -----
    def get_user_history(self, student_id) -> dict:
        """Return {'current': [...], 'reservations': [...], 'past': [...]} for a user."""
        rows = db_manager.execute_query(
            """SELECT ub.*, b.BookName, b.Auth
               FROM user_book ub JOIN book b ON ub.BookId = b.BookId
               WHERE ub.StudentId = ?
               ORDER BY ub.BorrowTime DESC""",
            (clean(student_id),),
        )
        result = {"current": [], "reservations": [], "past": []}
        for row in rows:
            item = _with_due(row)
            if row["BorrowState"] == 1:
                result["current"].append(item)
            elif row["BookingState"] > 0:
                result["reservations"].append(item)
            else:
                result["past"].append(item)
        result["reservations"].sort(key=lambda r: r["BookingState"])
        return result

    def get_active_loans(self) -> list:
        rows = db_manager.execute_query(
            """SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.BorrowState
               FROM user_book ub
               JOIN user u ON u.StudentId = ub.StudentId
               JOIN book b ON b.BookId = ub.BookId
               WHERE ub.BorrowState = 1
               ORDER BY ub.BorrowTime"""
        )
        return [_with_due(row) for row in rows]

    def get_reservation_queues(self) -> list:
        return db_manager.execute_query(
            """SELECT ub.BookId, b.BookName, ub.BookingState AS QueuePosition, ub.StudentId, u.Name
               FROM user_book ub
               JOIN user u ON u.StudentId = ub.StudentId
               JOIN book b ON b.BookId = ub.BookId
               WHERE ub.BookingState > 0
               ORDER BY ub.BookId, ub.BookingState"""
        )

    def get_book_circulation(self, book_id) -> dict:
        """Return current loans and reservation queue for one book."""
        book_id = clean(book_id)
        loans = db_manager.execute_query(
            """SELECT ub.StudentId, u.Name, ub.BorrowTime
               FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId
               WHERE ub.BookId = ? AND ub.BorrowState = 1
               ORDER BY ub.BorrowTime""",
            (book_id,),
        )
        reservations = db_manager.execute_query(
            """SELECT ub.StudentId, u.Name, ub.BookingState AS QueuePosition
               FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId
               WHERE ub.BookId = ? AND ub.BookingState > 0
               ORDER BY ub.BookingState""",
            (book_id,),
        )
        loans = [_with_due(row) for row in loans]
        return {"loans": loans, "reservations": reservations}


borrow_service = BorrowService()
