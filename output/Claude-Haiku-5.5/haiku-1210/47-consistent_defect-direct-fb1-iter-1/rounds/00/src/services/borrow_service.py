"""Circulation: borrowing, returning and the reservation queue."""
from datetime import date, timedelta

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_COPIES_PER_USER_PER_BOOK,
)
from services.auth_service import auth_service
from services.book_service import sync_reservations
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import clean_text, validator


def _today():
    return date.today().isoformat()


def _one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


def _scalar(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return row[0] if row is not None else 0


def _annotate(row):
    """Add DueDate and Overdue fields to a loan row."""
    try:
        due = date.fromisoformat(str(row["BorrowTime"])) + timedelta(days=LOAN_PERIOD_DAYS)
        row["DueDate"] = due.isoformat()
        row["Overdue"] = "YES" if date.today() > due else "no"
    except ValueError:
        row["DueDate"] = "unknown"
        row["Overdue"] = "unknown"
    return row


def _check_ids(student_id, book_id):
    sid = clean_text(student_id)
    bid = clean_text(book_id)
    ok, error = validator.validate_student_id(sid)
    if not ok:
        return None, None, error
    ok, error = validator.validate_book_id(bid)
    if not ok:
        return None, None, error
    return sid, bid, ""


class BorrowService:
    """Borrow, return and reserve books, and query circulation records."""

    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (success, message)."""
        sid, bid, error = _check_ids(student_id, book_id)
        if error:
            return False, error
        title, due = "", ""
        try:
            with db_manager.transaction() as conn:
                user = _one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("Student ID not found. Please register first.")
                book = _one(
                    conn,
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                )
                if book is None:
                    raise BusinessError("Book ID not found.")
                title = book["BookName"]
                if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
                    raise BusinessError(
                        f"Insufficient stock: '{title}' is currently out of stock. You may reserve it instead."
                    )
                held = _one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                )
                if held is None and book["NumCanBorrow"] <= book["NumBookinged"]:
                    raise BusinessError("All available copies are reserved for users in the queue.")
                copies = _scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if copies >= MAX_COPIES_PER_USER_PER_BOOK:
                    raise BusinessError(
                        f"This book has already been borrowed by you (maximum {MAX_COPIES_PER_USER_PER_BOOK} copies per user)."
                    )
                limit = MAX_BORROW_ADMIN if user["IsAdmin"] else MAX_BORROW_REGULAR
                total = _scalar(
                    conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )
                if total >= limit:
                    raise BusinessError(f"Borrowing limit reached: you may hold at most {limit} books.")
                if held is not None:
                    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (held["RecordId"],))
                    sync_reservations(conn, bid)
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, _today()),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("borrow_book", sid, f"Borrowed book {bid} '{title}'")
        return True, f"Borrowed '{title}' successfully. Due date: {due}."

    def return_book(self, student_id, book_id):
        """Return one borrowed copy and notify the next reservation holder. Returns (success, message)."""
        sid, bid, error = _check_ids(student_id, book_id)
        if error:
            return False, error
        next_holder = None
        try:
            with db_manager.transaction() as conn:
                loan = _one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if loan is None:
                    raise BusinessError("No active loan of this book was found for this student ID.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (_today(), loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumStorage, NumCanBorrow + 1), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_holder = _one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        message = f"Book returned successfully on {_today()}."
        if next_holder is not None:
            holder = next_holder["StudentId"]
            log_system_event("reservation_notice", f"Book {bid} is available for {holder}")
            message += f" The next user in the queue ({holder}) has been notified."
        log_operation("return_book", sid, f"Returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid, error = _check_ids(student_id, book_id)
        if error:
            return False, error
        position = 0
        title = ""
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessError("Student ID not found. Please register first.")
                book = _one(
                    conn,
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                )
                if book is None:
                    raise BusinessError("Book ID not found.")
                title = book["BookName"]
                if book["NumStorage"] <= 0:
                    raise BusinessError("This book has no copies in stock, so it cannot be reserved.")
                if book["NumCanBorrow"] > book["NumBookinged"]:
                    raise BusinessError("Copies are available now. Please borrow the book directly instead.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError("The reservation queue is full (reservations are limited to the stock quantity).")
                existing = _one(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                )
                if existing is not None:
                    raise BusinessError(
                        f"You are already in the reservation queue (position {existing['BookingState']})."
                    )
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today(), position),
                )
                sync_reservations(conn, bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("reserve_book", sid, f"Reserved book {bid}, queue number {position}")
        return True, (
            f"Reservation successful for '{title}'. Your queue number is {position}. "
            "You will be notified when a copy is returned."
        )

    def cancel_reservation(self, student_id, book_id):
        """Remove a user's place in a reservation queue. Returns (success, message)."""
        sid, bid, error = _check_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                row = _one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                )
                if row is None:
                    raise BusinessError("No reservation was found for this student and book.")
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
                sync_reservations(conn, bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("cancel_reservation", sid, f"Cancelled reservation for book {bid}")
        return True, "Reservation cancelled."

    def get_user_circulation(self, student_id):
        """Return {'current', 'history', 'reservations'} lists for a student."""
        sid = clean_text(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? ORDER BY ub.RecordId DESC",
            (sid,),
        )
        result = {"current": [], "history": [], "reservations": []}
        for row in rows:
            if row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["BorrowState"]:
                result["current"].append(_annotate(row))
            else:
                result["history"].append(row)
        return result

    def get_active_loans(self):
        """All currently borrowed copies, annotated with due dates."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
            "ORDER BY ub.BorrowTime, ub.RecordId"
        )
        return [_annotate(row) for row in rows]

    def get_overdue_loans(self):
        """Currently borrowed copies past the loan period."""
        return [row for row in self.get_active_loans() if row["Overdue"] == "YES"]


borrow_service = BorrowService()
