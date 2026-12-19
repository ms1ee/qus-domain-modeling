"""Circulation service: borrowing, returning and reserving books inside ACID transactions."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services.auth_service import auth_service
from services.errors import DB_ERROR_MESSAGE, DB_EXCEPTIONS, BusinessError
from services.queue_helper import release_queue_position
from utils.database import db_manager, fetch_one
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

LOAN_SELECT = (
    "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, b.Auth, ub.BorrowTime, ub.ReturnTime, "
    "ub.BorrowState, ub.BookingState FROM user_book ub "
    "JOIN user u ON u.StudentId = ub.StudentId "
    "JOIN book b ON b.BookId = ub.BookId"
)

OUT_OF_STOCK_MESSAGE = (
    "Insufficient stock - the book is out of stock (insufficient stock: no copies are available). "
    "You can reserve this book instead."
)


def _today():
    return date.today().isoformat()


def _parse_date(text):
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _is_out_of_stock(book_row):
    """A book is out of stock when either the stock quantity or the available count is exhausted."""
    return int(book_row["NumStorage"] or 0) <= 0 or int(book_row["NumCanBorrow"] or 0) <= 0


class BorrowService:
    """Implements borrowing, returning and reservation rules."""

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return err
        ok, err = validator.validate_book_id(book_id)
        if not ok:
            return err
        return ""

    @staticmethod
    def _check_identity(student_id):
        """Identity verification: a session must exist, and regular users may only act for themselves."""
        current = auth_service.current_user
        if current is None:
            return "Please log in before borrowing books."
        if not current.is_administrator and current.student_id != student_id:
            return "Identity check failed: you can only borrow books with your own student ID."
        return ""

    def borrow_book(self, student_id, book_id):
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        error = self._validate_ids(sid, bid)
        if error:
            return False, error

        # Inventory check comes first: an out-of-stock book is always refused with a stock message.
        stock_rows = db_manager.execute_query(
            "SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
        )
        if stock_rows and _is_out_of_stock(stock_rows[0]):
            return False, OUT_OF_STOCK_MESSAGE

        error = self._check_identity(sid)
        if error:
            log_operation("borrow_denied", auth_service.current_actor(), f"student={sid} book={bid}")
            return False, error
        title = ""
        due = None
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found. Please check the book ID.")
                if _is_out_of_stock(book):
                    raise BusinessError(OUT_OF_STOCK_MESSAGE)
                user = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found. Please check your student ID or register first.")
                current = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if current is not None and int(current["BorrowState"] or 0) == 1:
                    raise BusinessError("Duplicate borrow: you have already borrowed this book and not returned it.")
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_USER
                borrowed = fetch_one(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )["c"]
                if borrowed >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached ({borrowed}/{limit}). Return a book before borrowing another."
                    )
                head = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState ASC LIMIT 1",
                    (bid,),
                )
                if head is not None and head["StudentId"] != sid:
                    raise BusinessError("Available copies are reserved for users ahead of you in the reservation queue.")

                today = _today()
                position = int(current["BookingState"] or 0) if current is not None else 0
                if current is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                    if position > 0:
                        release_queue_position(conn, bid, position)
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, "
                    "NumCanBorrow = MAX(0, MIN(NumCanBorrow, NumStorage - 1)), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
                due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        except BusinessError as exc:
            return False, str(exc)
        except DB_EXCEPTIONS as exc:
            log_error("borrow_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("borrow", sid, f"book={bid}")
        return True, (
            f"Borrow successful! '{title}' (ID: {bid}) borrowed on {today}. "
            f"Please return it by {due.isoformat()}."
        )

    def return_book(self, student_id, book_id):
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        today = _today()
        title = ""
        overdue = False
        head = None
        try:
            with db_manager.transaction() as conn:
                current = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if current is None:
                    raise BusinessError("Return failed: you have not borrowed this book.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book record not found.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, "
                    "NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage + 1), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                borrow_day = _parse_date(current["BorrowTime"])
                if borrow_day is not None and (date.today() - borrow_day).days > LOAN_PERIOD_DAYS:
                    overdue = True
                head = fetch_one(
                    conn,
                    "SELECT ub.StudentId, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                    "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState ASC LIMIT 1",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DB_EXCEPTIONS as exc:
            log_error("return_book", str(exc))
            return False, DB_ERROR_MESSAGE
        messages = [f"Return successful! '{title}' (ID: {bid}) returned on {today}."]
        if overdue:
            messages.append(f"Notice: this book was returned after the {LOAN_PERIOD_DAYS}-day loan period (overdue).")
        if head is not None:
            messages.append(
                f"Reservation queue: {head['Name']} ({head['StudentId']}) is first in line and has been notified."
            )
            log_system_event("reservation_notice", f"book={bid} notified={head['StudentId']}")
        log_operation("return", sid, f"book={bid} overdue={overdue}")
        return True, "\n".join(messages)

    def reserve_book(self, student_id, book_id):
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        today = _today()
        title = ""
        position = 0
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found. Please check your student ID.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found. Please check the book ID.")
                current = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if current is not None and int(current["BorrowState"] or 0) == 1:
                    raise BusinessError("You are currently borrowing this book; reservation is not needed.")
                if current is not None and int(current["BookingState"] or 0) > 0:
                    raise BusinessError(
                        f"You are already in the reservation queue (position {current['BookingState']})."
                    )
                if not _is_out_of_stock(book):
                    raise BusinessError("Copies are available now. Please borrow the book instead of reserving it.")
                loaned = fetch_one(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )["c"]
                total_copies = int(book["NumStorage"] or 0) + int(loaned)
                queued = int(book["NumBookinged"] or 0)
                if queued >= total_copies:
                    raise BusinessError("The reservation queue for this book is full.")
                position = queued + 1
                if current is not None:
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
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DB_EXCEPTIONS as exc:
            log_error("reserve_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("reserve", sid, f"book={bid} queue_position={position}")
        return True, f"Reservation successful! You are number {position} in the queue for '{title}' (ID: {bid})."

    def get_user_loans(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for one user."""
        result = {"borrowed": [], "reservations": [], "history": []}
        sid = (student_id or "").strip()
        if not sid:
            return result
        result["borrowed"] = db_manager.execute_query(
            LOAN_SELECT + " WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (sid,)
        )
        result["reservations"] = db_manager.execute_query(
            LOAN_SELECT + " WHERE ub.StudentId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (sid,)
        )
        result["history"] = db_manager.execute_query(
            LOAN_SELECT + " WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
            "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC",
            (sid,),
        )
        return result

    def get_all_active_loans(self):
        return db_manager.execute_query(LOAN_SELECT + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")

    def get_all_reservations(self):
        return db_manager.execute_query(
            LOAN_SELECT + " WHERE ub.BookingState > 0 ORDER BY b.BookName, ub.BookingState"
        )


borrow_service = BorrowService()
