"""Circulation: borrowing, returning, reservations and loan records."""
from datetime import date, timedelta

from config.settings import BUSINESS_RULES
from services.common import DB_ERROR_MSG, clean, current_actor
from utils.database import DatabaseError, ServiceError, db_manager
from utils.logger import log_operation
from utils.validators import validator


class BorrowService:
    """Business rules for loans and reservations. Each state change runs in a transaction."""

    @staticmethod
    def _check_ids(student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, ""

    def borrow_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        due = today + timedelta(days=BUSINESS_RULES["loan_period_days"])
        max_copies = BUSINESS_RULES["max_copies_per_user_per_book"]
        try:
            with db_manager.transaction() as conn:
                # Identity verification: the borrower must be a registered user.
                user = conn.execute(
                    "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)
                ).fetchone()
                if user is None:
                    raise ServiceError(
                        "Authentication failed: this student ID is not registered. "
                        "Please register before borrowing."
                    )
                book = conn.execute(
                    "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if book is None:
                    raise ServiceError("Book ID not found.")
                # Duplicate borrowing check comes before the stock check so that a
                # third attempt reports the duplicate even when stock has run out.
                same = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()[0]
                if same >= max_copies:
                    raise ServiceError(
                        f"Duplicate borrowing blocked: this book has already been borrowed by the "
                        f"current user (already borrowed {same} copies). The maximum is "
                        f"{max_copies} copies per book."
                    )
                if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
                    raise ServiceError(
                        f"Insufficient stock: '{book['BookName']}' is currently out of stock. "
                        "You can reserve it instead."
                    )
                limit = (
                    BUSINESS_RULES["borrow_limit_admin"]
                    if user["IsAdmin"]
                    else BUSINESS_RULES["borrow_limit_user"]
                )
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()[0]
                if active >= limit:
                    raise ServiceError(
                        f"Borrowing limit reached ({limit} books). Return a book before borrowing more."
                    )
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
        except ServiceError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("BORROW", sid, f"borrowed book {bid}, due {due.isoformat()}")
        return True, f"Borrow successful. Book ID {bid} is due on {due.isoformat()}."

    def return_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()
        notified = None
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise ServiceError("No active loan of this book was found for this student ID.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                nxt = conn.execute(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                if nxt is not None:
                    # The first user in the queue is notified and leaves the queue.
                    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (nxt["RecordId"],))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                        (bid,),
                    )
                    notified = nxt["StudentId"]
        except ServiceError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("RETURN", sid, f"returned book {bid}")
        message = f"Return successful. Book ID {bid} has been returned on {today}."
        if notified:
            message += f" Reservation queue: student {notified} has been notified that the book is available."
            log_operation("RESERVE_NOTIFY", notified, f"book {bid} available for reserved pickup")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    raise ServiceError("Authentication failed: this student ID is not registered. Please register before reserving.")
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise ServiceError("Book ID not found.")
                if book["NumCanBorrow"] > 0:
                    raise ServiceError("This book is currently available. Please borrow it directly.")
                already = conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if already is not None:
                    raise ServiceError("You are already in the reservation queue for this book.")
                loans = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()[0]
                queued = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                ).fetchone()[0]
                if queued >= loans:
                    raise ServiceError(
                        "The reservation queue is full for this book (reservations cannot exceed copies on loan)."
                    )
                position = queued + 1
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
        except ServiceError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("RESERVE", sid, f"reserved book {bid}, queue position {position}")
        return True, f"Reservation successful. Your queue number for '{book['BookName']}' is {position}."

    def get_user_records(self, student_id) -> dict:
        """Return a user's borrowed items, reservations and past history."""
        sid = clean(student_id)
        result = {"borrowed": [], "reservations": [], "history": []}
        if not sid:
            return result
        try:
            rows = db_manager.execute_query(
                "SELECT ur.RecordId AS record_id, ur.BookId AS book_id, ur.BorrowTime AS borrow_time, "
                "ur.ReturnTime AS return_time, ur.BorrowState AS borrow_state, "
                "ur.BookingState AS booking_state, b.BookName AS book_name "
                "FROM user_book ur LEFT JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.StudentId = ? ORDER BY ur.BorrowTime DESC, ur.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return result
        period = timedelta(days=BUSINESS_RULES["loan_period_days"])
        today = date.today()
        for row in rows:
            item = dict(row)
            item["book_name"] = item.get("book_name") or "(book no longer in catalogue)"
            if item["booking_state"] > 0:
                result["reservations"].append(item)
            elif item["borrow_state"]:
                due = date.fromisoformat(item["borrow_time"]) + period
                item["due_date"] = due.isoformat()
                item["overdue"] = today > due
                result["borrowed"].append(item)
            else:
                result["history"].append(item)
        return result

    def get_overdue_loans(self) -> list[dict]:
        """Return active loans that exceed the loan period."""
        days = BUSINESS_RULES["loan_period_days"]
        try:
            return db_manager.execute_query(
                "SELECT ur.StudentId AS student_id, ur.BookId AS book_id, ur.BorrowTime AS borrow_time, "
                "b.BookName AS book_name FROM user_book ur LEFT JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.BorrowState = 1 AND ur.BorrowTime < date('now', ?) ORDER BY ur.BorrowTime",
                (f"-{days} days",),
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
