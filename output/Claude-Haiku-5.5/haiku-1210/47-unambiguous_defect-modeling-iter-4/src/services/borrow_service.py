"""Circulation service: borrowing, returning, reserving and loan queries."""
import datetime

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.book_service import remove_reservation_in_conn
from services.user_service import user_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

_DB_FAILURE = "The operation failed because of a database error. Please try again."

_LOAN_SELECT = (
    "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BookingState, "
    "b.BookName, b.Auth, u.Name AS UserName "
    "FROM user_book ub JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
)


def _parse_date(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def compute_due_date(borrow_time):
    start = _parse_date(borrow_time)
    if start is None:
        return None
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time) -> bool:
    start = _parse_date(borrow_time)
    if start is None:
        return False
    return datetime.date.today() > start + datetime.timedelta(days=LOAN_PERIOD_DAYS)


def _clean(value) -> str:
    return str(value or "").strip()


class BorrowService:
    @staticmethod
    def decorate_loan(row: dict) -> dict:
        row["DueDate"] = compute_due_date(row.get("BorrowTime")) or "-"
        row["Status"] = "OVERDUE" if is_overdue(row.get("BorrowTime")) else "On loan"
        return row

    def borrow_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            user = user_service.get_user_by_id(sid)
            if user is None:
                return False, "User not found. Please check the student ID or register first."
            role_key = "admin" if user.is_admin else "user"
            limit = BORROW_LIMITS[role_key]
            today_text = datetime.date.today().isoformat()
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                existing = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                ).fetchone()
                if existing is not None and int(existing["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(f"Duplicate borrow: '{book['BookName']}' is already on loan to you.")
                loan_count = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["total"]
                if loan_count >= limit:
                    role = "administrator" if user.is_admin else "regular user"
                    raise BusinessRuleError(
                        f"Borrowing limit reached: a {role} may hold at most {limit} books. Return a book first."
                    )
                available = int(book["NumCanBorrow"] or 0)
                if available <= 0:
                    raise BusinessRuleError(
                        "Insufficient stock: no copies are available. You can reserve this book to join the queue."
                    )
                head = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                if head is not None and head["StudentId"] != sid and available <= int(book["NumBookinged"] or 0):
                    raise BusinessRuleError("The remaining copies are reserved for users waiting in the queue.")
                if existing is not None and int(existing["BookingState"] or 0) > 0:
                    remove_reservation_in_conn(conn, sid, bid)
                if existing is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today_text),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today_text, sid, bid),
                    )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
                remaining = available - 1
                due = compute_due_date(today_text)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("borrow", str(exc))
            return False, _DB_FAILURE
        log_operation("borrow", sid, f"book_id={bid}")
        return True, (
            f"Borrow successful! '{title}' is due on {due}. "
            f"Remaining available copies: {remaining}."
        )

    def return_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT ub.BorrowTime, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                    "WHERE ub.StudentId = ? AND ub.BookId = ? AND ub.BorrowState = 1",
                    (sid, bid),
                ).fetchone()
                if row is None:
                    raise BusinessRuleError("You do not have this book on loan.")
                was_overdue = is_overdue(row["BorrowTime"])
                today_text = datetime.date.today().isoformat()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today_text, sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                head = conn.execute(
                    "SELECT ub.StudentId, u.Name AS UserName FROM user_book ub "
                    "JOIN user u ON u.StudentId = ub.StudentId "
                    "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                title = row["BookName"]
                message = f"Return successful! '{title}' was returned on {today_text}."
                if was_overdue:
                    message += " Note: the book was returned after the due date."
                if head is not None:
                    message += (
                        f" Reservation queue: {head['UserName']} ({head['StudentId']}) "
                        "has been notified that the book is available."
                    )
                    log_system_event("reservation_notice", f"book_id={bid} student_id={head['StudentId']}")
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("return", str(exc))
            return False, _DB_FAILURE
        log_operation("return", sid, f"book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        try:
            if user_service.get_user_by_id(sid) is None:
                return False, "User not found. Please check the student ID."
            today_text = datetime.date.today().isoformat()
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                existing = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                ).fetchone()
                if existing is not None and int(existing["BorrowState"] or 0) == 1:
                    raise BusinessRuleError("You already have this book on loan; no reservation is needed.")
                if existing is not None and int(existing["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue (queue number {existing['BookingState']})."
                    )
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise BusinessRuleError("The book is currently available. Please borrow it instead.")
                if int(book["NumBookinged"] or 0) >= int(book["NumStorage"] or 0):
                    raise BusinessRuleError("The reservation queue is full (reservations cannot exceed stock).")
                position = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) AS top FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["top"] + 1
                if existing is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today_text, position),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("reserve", str(exc))
            return False, _DB_FAILURE
        log_operation("reserve", sid, f"book_id={bid} queue={position}")
        return True, f"Reservation successful! Queue number for '{title}': {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                removed = remove_reservation_in_conn(conn, sid, bid)
                if removed is None:
                    raise BusinessRuleError("No active reservation was found for this book.")
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("cancel_reservation", str(exc))
            return False, _DB_FAILURE
        log_operation("cancel_reservation", sid, f"book_id={bid}")
        return True, "Reservation cancelled. Later reservations moved up in the queue."

    # ----- queries --------------------------------------------------------
    def get_user_loans(self, student_id) -> list:
        rows = db_manager.execute_query(
            _LOAN_SELECT + "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (_clean(student_id),),
        )
        return [self.decorate_loan(row) for row in rows]

    def get_user_history(self, student_id) -> list:
        return db_manager.execute_query(
            _LOAN_SELECT + "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
            "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC",
            (_clean(student_id),),
        )

    def get_user_reservations(self, student_id) -> list:
        return db_manager.execute_query(
            _LOAN_SELECT + "WHERE ub.StudentId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (_clean(student_id),),
        )

    def get_all_active_loans(self) -> list:
        rows = db_manager.execute_query(_LOAN_SELECT + "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [self.decorate_loan(row) for row in rows]

    def get_overdue_loans(self) -> list:
        return [row for row in self.get_all_active_loans() if row["Status"] == "OVERDUE"]


borrow_service = BorrowService()
