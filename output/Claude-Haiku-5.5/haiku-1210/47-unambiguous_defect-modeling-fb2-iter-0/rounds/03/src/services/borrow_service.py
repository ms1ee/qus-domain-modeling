"""Circulation: borrowing, returning, reservations and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from models.user_book import UserBook, parse_date
from services.auth_service import auth_service
from utils.database import (
    DB_ERROR_MESSAGE,
    BusinessError,
    DatabaseError,
    db_manager,
)
from utils.logger import log_operation
from utils.validators import first_error, validator


def _view(record: UserBook) -> dict:
    """Flatten a circulation record into a display dictionary."""
    due = record.due_date(LOAN_PERIOD_DAYS)
    if record.is_borrowed:
        status = "Overdue" if record.is_overdue(LOAN_PERIOD_DAYS) else "Borrowed"
    elif record.is_reserved:
        status = "Reserved"
    elif record.return_time:
        status = "Returned"
    else:
        status = "Unknown"
    return {
        "StudentId": record.student_id,
        "BookId": record.book_id,
        "BookName": record.book_name or "",
        "Auth": record.author or "",
        "BorrowTime": record.borrow_time or "",
        "ReturnTime": record.return_time or "",
        "DueDate": due.isoformat() if due else "",
        "QueuePosition": record.booking_state or "",
        "Status": status,
    }


class BorrowService:
    """Borrowing, return and reservation workflows with transactional integrity."""

    _JOIN_SQL = ("SELECT ub.*, b.BookName AS BookName, b.Auth AS Auth "
                 "FROM user_book ub JOIN book b ON b.BookId = ub.BookId ")

    # ----- helpers ----------------------------------------------------------
    @staticmethod
    def _normalize(student_id, book_id):
        """Basic checks only; existence is verified against the database in the transaction."""
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        if not sid:
            return sid, bid, "Student ID cannot be empty."
        if not bid:
            return sid, bid, "Book ID cannot be empty."
        if len(sid) > 20 or len(bid) > 30:
            return sid, bid, "Student ID or book ID is too long."
        return sid, bid, None

    @staticmethod
    def _load_user(conn, sid):
        row = conn.execute("SELECT * FROM user WHERE StudentId = ?", (sid,)).fetchone()
        if row is None:
            raise BusinessError("Identity verification failed: the student ID is not registered.")
        return row

    @staticmethod
    def _load_book(conn, bid):
        row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
        if row is None:
            raise BusinessError("Book not found. Please check the book ID.")
        return row

    @staticmethod
    def _load_record(conn, sid, bid):
        return conn.execute(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)).fetchone()

    @staticmethod
    def _renumber_queue(conn, bid):
        """Keep reservation queue positions consecutive (1..n)."""
        rows = conn.execute(
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState ASC",
            (bid,),
        ).fetchall()
        for position, row in enumerate(rows, start=1):
            conn.execute(
                "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                (position, row["StudentId"], bid),
            )

    # ----- borrowing / returning -------------------------------------------
    def borrow_book(self, student_id, book_id):
        # Identity verification: a logged-in user is required, and regular users
        # may only borrow on their own account (administrators may act for others).
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in before borrowing."
        sid, bid, error = self._normalize(student_id, book_id)
        if error:
            return False, error
        if not current.is_admin_user and current.student_id != sid:
            return False, "You can only borrow books for your own account."
        today = date.today()
        now = today.isoformat()
        try:
            with db_manager.transaction() as conn:
                user = self._load_user(conn, sid)
                book = self._load_book(conn, bid)
                record = self._load_record(conn, sid, bid)
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise BusinessError("Duplicate borrowing: you have already borrowed this book.")
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ).fetchone()["total"]
                if active >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached: at most {limit} books can be borrowed at once. "
                        "Return a book before borrowing another.")
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise BusinessError(
                        f"Insufficient stock: '{book['BookName']}' has no copies available. "
                        "You may reserve it to join the queue.")
                if record is not None and int(record["BookingState"] or 0) > 0:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (now, sid, bid),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (bid,))
                    self._renumber_queue(conn, bid)
                elif record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (now, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, now),
                    )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                book_name = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid} due={due.isoformat()}")
        return True, (f"Borrow successful! '{book_name}' was borrowed on {now}. "
                      f"Please return it by {due.isoformat()}.")

    def return_book(self, student_id, book_id):
        sid, bid, error = self._normalize(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                self._load_user(conn, sid)
                book = self._load_book(conn, bid)
                record = self._load_record(conn, sid, bid)
                if record is None or int(record["BorrowState"] or 0) != 1:
                    raise BusinessError("No active loan of this book was found on this account.")
                borrow_date = parse_date(record["BorrowTime"])
                days_out = (today - borrow_date).days if borrow_date else 0
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_row = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState ASC LIMIT 1",
                    (bid,),
                ).fetchone()
                next_student = next_row["StudentId"] if next_row else None
                book_name = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        message = f"Return successful! '{book_name}' was returned on {today.isoformat()}."
        if days_out > LOAN_PERIOD_DAYS:
            message += f" The book was returned {days_out - LOAN_PERIOD_DAYS} day(s) overdue."
        if next_student:
            message += f" Next in the reservation queue: student {next_student} has been notified."
            log_operation("RESERVATION_NOTIFY", next_student, f"book={bid} is available")
        log_operation("RETURN", sid, f"book={bid}")
        return True, message

    # ----- reservations -----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        sid, bid, error = self._normalize(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                self._load_user(conn, sid)
                book = self._load_book(conn, bid)
                record = self._load_record(conn, sid, bid)
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise BusinessError("You have already borrowed this book.")
                if record is not None and int(record["BookingState"] or 0) > 0:
                    raise BusinessError(
                        f"You already have a reservation for this book (queue number {record['BookingState']}).")
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise BusinessError("This book is currently available. Please borrow it directly.")
                reserved = int(book["NumBookinged"] or 0)
                if reserved >= int(book["NumStorage"] or 0):
                    raise BusinessError("The reservation queue for this book is full.")
                position = reserved + 1
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 0, BookingState = ?, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (position, today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                book_name = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful! You are number {position} in the queue for '{book_name}'."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = self._normalize(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                self._load_user(conn, sid)
                self._load_book(conn, bid)
                record = self._load_record(conn, sid, bid)
                if record is None or int(record["BookingState"] or 0) == 0:
                    raise BusinessError("No active reservation was found for this book.")
                conn.execute(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                self._renumber_queue(conn, bid)
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVATION_CANCEL", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    # ----- queries ----------------------------------------------------------
    def list_user_records(self, student_id) -> dict:
        """Return borrowed, reserved and history records for a user."""
        result = {"borrowed": [], "reserved": [], "history": []}
        sid = "" if student_id is None else str(student_id).strip()
        if not sid or len(sid) > 20:
            return result
        try:
            rows = db_manager.execute_query(
                self._JOIN_SQL + "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC", (sid,))
        except DatabaseError:
            return result
        for row in rows:
            record = UserBook.from_row(row)
            view = _view(record)
            if record.is_borrowed:
                result["borrowed"].append(view)
            elif record.is_reserved:
                result["reserved"].append(view)
            elif record.return_time:
                result["history"].append(view)
        return result

    def list_active_loans(self) -> list:
        try:
            rows = db_manager.execute_query(
                self._JOIN_SQL + "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime ASC")
        except DatabaseError:
            return []
        return [_view(UserBook.from_row(row)) for row in rows]

    def list_reservation_queues(self) -> list:
        try:
            rows = db_manager.execute_query(
                self._JOIN_SQL + "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")
        except DatabaseError:
            return []
        return [_view(UserBook.from_row(row)) for row in rows]

    def get_book_status(self, book_id):
        """Return the book, its active borrowers and its reservation queue, or None."""
        bid = "" if book_id is None else str(book_id).strip()
        if not bid or len(bid) > 30:
            return None
        from services.book_service import book_service
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                self._JOIN_SQL + "WHERE ub.BookId = ? AND (ub.BorrowState = 1 OR ub.BookingState > 0) "
                "ORDER BY ub.BorrowState DESC, ub.BookingState ASC", (bid,))
        except DatabaseError:
            rows = []
        views = [_view(UserBook.from_row(row)) for row in rows]
        return {
            "book": book,
            "borrowers": [v for v in views if v["Status"] in ("Borrowed", "Overdue")],
            "queue": [v for v in views if v["Status"] == "Reserved"],
        }


borrow_service = BorrowService()
