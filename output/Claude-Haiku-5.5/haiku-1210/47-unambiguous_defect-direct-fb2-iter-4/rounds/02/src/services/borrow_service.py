"""Circulation services: borrowing, returning, reservations and record queries."""
from datetime import date, timedelta

from config.settings import ADMIN_BORROW_LIMIT, LOAN_PERIOD_DAYS, USER_BORROW_LIMIT
from services.auth_service import auth_service
from services.circulation_utils import due_date_of, enrich_loan, release_reservation, today_str
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

GENERIC_DB_ERROR = "A database error occurred. Please try again."
IDENTITY_ERROR = "Identity check failed: this student ID is not registered or is invalid."
LOGIN_REQUIRED_ERROR = "Authentication required: please log in before borrowing a book."


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _check_identity(student_id):
    """Return (True, sid) if the ID is well formed and matches the session, else (False, message)."""
    sid = _text(student_id)
    ok, err = validator.validate_student_id(sid)
    if not ok:
        return False, f"{IDENTITY_ERROR} ({err})"
    current = auth_service.current_user
    if current is not None and not auth_service.is_admin() and current["StudentId"] != sid:
        return False, "Identity check failed: you can only borrow or reserve books under your own student ID."
    return True, sid


class BorrowService:
    """All circulation business rules, executed inside transactions."""

    def borrow_book(self, student_id, book_id):
        if auth_service.current_user is None:
            return False, LOGIN_REQUIRED_ERROR
        ok, result = _check_identity(student_id)
        if not ok:
            return False, result
        sid = result
        bid = _text(book_id)
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        info = {}
        try:
            with db_manager.transaction() as tx:
                users = tx.query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    raise BusinessError(IDENTITY_ERROR)
                books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessError("Book not found. Please check the book ID.")
                book = books[0]
                info["title"] = book["BookName"]
                existing = tx.query("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                record = existing[0] if existing else None
                if record and int(record["BorrowState"] or 0) == 1:
                    raise BusinessError("Duplicate borrow: this book is already on loan to you. Return it first.")
                limit = ADMIN_BORROW_LIMIT if int(users[0]["IsAdmin"] or 0) == 1 else USER_BORROW_LIMIT
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["c"]
                if active >= limit:
                    raise BusinessError(f"Borrowing limit reached: at most {limit} books can be on loan at once.")
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise BusinessError(
                        "Insufficient stock: no copies are available. You can reserve this book to join the queue."
                    )
                today = today_str()
                tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if record:
                    if int(record["BookingState"] or 0) > 0:
                        release_reservation(tx, sid, bid)
                    tx.update(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BORROW", sid, f"book {bid} borrowed, due {due}")
        return True, (
            f"Borrowing successful: '{info.get('title', bid)}' (ID: {bid}). "
            f"Due date: {due}. Stock decreased by 1."
        )

    def return_book(self, student_id, book_id):
        ok, result = _check_identity(student_id)
        if not ok:
            return False, result
        sid = result
        bid = _text(book_id)
        info = {}
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                )
                if not rows:
                    raise BusinessError("No active loan for this book was found under your account.")
                record = rows[0]
                today = date.today()
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                queue = tx.query(
                    "SELECT ub.StudentId, u.Name FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
                    "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState LIMIT 1",
                    (bid,),
                )
                info["queue"] = queue[0] if queue else None
                info["overdue_days"] = 0
                try:
                    due = due_date_of(record["BorrowTime"])
                    if today > due:
                        info["overdue_days"] = (today - due).days
                except (TypeError, ValueError):
                    pass
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        message = "Return successful. Stock increased by 1."
        if info["overdue_days"]:
            message += f" Note: the book was returned {info['overdue_days']} day(s) overdue."
        if info["queue"]:
            nxt = info["queue"]
            log_operation("RESERVATION_NOTIFY", nxt["StudentId"], f"book {bid} is available for pickup")
            message += f" Notification sent to {nxt['Name']} ({nxt['StudentId']}), next in the reservation queue."
        log_operation("RETURN", sid, f"book {bid} returned")
        return True, message

    def reserve_book(self, student_id, book_id):
        ok, result = _check_identity(student_id)
        if not ok:
            return False, result
        sid = result
        bid = _text(book_id)
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        info = {}
        position = 0
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError(IDENTITY_ERROR)
                books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessError("Book not found. Please check the book ID.")
                book = books[0]
                info["title"] = book["BookName"]
                existing = tx.query("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                record = existing[0] if existing else None
                if record and int(record["BorrowState"] or 0) == 1:
                    raise BusinessError("You already have this book on loan.")
                if record and int(record["BookingState"] or 0) > 0:
                    raise BusinessError(
                        f"You are already in the reservation queue for this book (position {record['BookingState']})."
                    )
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise BusinessError("Copies are available now. Please borrow the book instead of reserving it.")
                if int(book["NumBookinged"] or 0) >= int(book["NumStorage"] or 0):
                    raise BusinessError("The reservation queue is full: reservations cannot exceed the stock quantity.")
                position = tx.query(
                    "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ?", (bid,)
                )[0]["m"] + 1
                if record:
                    tx.update(
                        "UPDATE user_book SET BorrowState = 0, BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today_str(), position),
                    )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        log_operation("RESERVE", sid, f"book {bid} queue position {position}")
        return True, (
            f"Reservation successful for '{info.get('title', bid)}'. "
            f"Your queue number is {position}. You will be notified when a copy is returned."
        )

    def cancel_reservation(self, student_id, book_id):
        sid = _text(student_id)
        bid = _text(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, f"{IDENTITY_ERROR} ({err})"
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                )
                if not rows:
                    raise BusinessError("No reservation was found for this book.")
                release_reservation(tx, sid, bid)
                tx.update(
                    "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND ReturnTime IS NULL",
                    (sid, bid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        log_operation("RESERVE_CANCEL", sid, f"book {bid} reservation cancelled")
        return True, "Your reservation has been cancelled."

    def get_user_records(self, student_id):
        sid = _text(student_id)
        try:
            current = db_manager.execute_query(
                "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (sid,),
            )
            history = db_manager.execute_query(
                "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
                "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC",
                (sid,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (sid,),
            )
        except DatabaseError:
            return None
        return {
            "current": [enrich_loan(row) for row in current],
            "history": history,
            "reservations": reservations,
        }

    def get_active_loans(self) -> list:
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name AS Name, ub.BookId, b.BookName, ub.BorrowTime "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
            )
        except DatabaseError:
            return []
        return [enrich_loan(row) for row in rows]

    def get_overdue_loans(self) -> list:
        return [row for row in self.get_active_loans() if row.get("Overdue")]

    def get_reservation_queues(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState, ub.StudentId, u.Name AS Name "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
