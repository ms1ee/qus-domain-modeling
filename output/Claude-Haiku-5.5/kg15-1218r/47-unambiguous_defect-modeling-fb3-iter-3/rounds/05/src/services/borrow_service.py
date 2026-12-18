"""Circulation service: borrowing, returning, reserving and circulation queries."""

import datetime

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import DB_ERROR_MESSAGE, DatabaseError, db_manager, fetch_one
from utils.logger import log_operation
from utils.validators import validator


def _today() -> str:
    return datetime.date.today().isoformat()


def compute_due_date(borrow_time):
    """Due date = borrow date + loan period. Returns YYYY-MM-DD or None."""
    try:
        start = datetime.date.fromisoformat(str(borrow_time))
    except (TypeError, ValueError):
        return None
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time) -> bool:
    due = compute_due_date(borrow_time)
    if due is None:
        return False
    return datetime.date.today() > datetime.date.fromisoformat(due)


def release_reservation_in_tx(conn, student_id, book_id) -> bool:
    """Remove a user's reservation inside an open transaction and renumber the queue."""
    row = conn.execute(
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    ).fetchone()
    if row is None or int(row["BookingState"] or 0) <= 0:
        return False
    position = int(row["BookingState"])
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )
    return True


class BorrowService:
    @staticmethod
    def _clean_ids(student_id, book_id):
        return (student_id or "").strip(), (book_id or "").strip()

    def borrow_book(self, student_id, book_id) -> tuple:
        """Borrow a book. Stock decreases by 1 (NumStorage and NumCanBorrow) and a loan record is created."""
        if not auth_service.is_logged_in():
            return False, (
                "Authentication required: you are not logged in. Please log in before borrowing a book."
            )
        sid, bid = self._clean_ids(student_id, book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, f"Identity check failed: {msg}"
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessRuleError("Identity check failed: this student ID is not registered.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                loan = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if loan and int(loan["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(
                        f"Duplicate borrowing: you already borrowed '{book['BookName']}'. "
                        "Return it before borrowing again."
                    )
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_USER
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )["c"]
                if active >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached (limit exceeded): at most {limit} books can be "
                        "borrowed at a time. Return a book before borrowing another."
                    )
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock (insufficient inventory): no copies of "
                        f"'{book['BookName']}' are in stock. You can reserve it instead."
                    )
                if loan and int(loan["BookingState"] or 0) > 0:
                    release_reservation_in_tx(conn, sid, bid)
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                today = _today()
                if loan:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                title = book["BookName"]
                remaining = int(book["NumCanBorrow"]) - 1
                due = compute_due_date(today)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("BORROW", sid, f"book={bid} due={due}")
        return True, (
            f"Borrow successful: '{title}' (ID {bid}). Borrow date {today}, "
            f"due date {due}. Copies left in stock: {remaining}."
        )

    def return_book(self, student_id, book_id) -> tuple:
        """Return a book: stock increases by 1, record is marked returned, queue is checked."""
        sid, bid = self._clean_ids(student_id, book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                loan = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if loan is None or int(loan["BorrowState"] or 0) != 1:
                    raise BusinessRuleError("Return failed: you do not have this book on loan.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                today = _today()
                days_out = (datetime.date.today() - datetime.date.fromisoformat(loan["BorrowTime"])).days
                late_days = max(0, days_out - LOAN_PERIOD_DAYS)
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_row = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except (DatabaseError, ValueError):
            return False, DB_ERROR_MESSAGE
        log_operation("RETURN", sid, f"book={bid} late_days={late_days}")
        message = f"Return successful: '{title}' (ID {bid}) returned on {today}."
        if late_days:
            message += f" The book was {late_days} day(s) overdue."
        if next_row:
            log_operation("RESERVATION_READY", next_row["StudentId"], f"book={bid} available")
            message += f" Reserved reader {next_row['StudentId']} has been notified."
        return True, message

    def reserve_book(self, student_id, book_id) -> tuple:
        """Join the reservation queue for a book that is currently out of stock.

        Queue capacity equals the total copies (stock on shelf plus copies on loan).
        """
        sid, bid = self._clean_ids(student_id, book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT 1 AS x FROM user WHERE StudentId = ?", (sid,)) is None:
                    raise BusinessRuleError("Identity check failed: this student ID is not registered.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                loan = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if loan and int(loan["BorrowState"] or 0) == 1:
                    raise BusinessRuleError("You already have this book on loan.")
                if loan and int(loan["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue (position {loan['BookingState']})."
                    )
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise BusinessRuleError("Copies are available now. Please borrow the book directly.")
                on_loan = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )["c"]
                capacity = int(book["NumStorage"] or 0) + int(on_loan)
                if int(book["NumBookinged"] or 0) >= capacity:
                    raise BusinessRuleError(
                        "The reservation queue is full (reservations cannot exceed the total copies)."
                    )
                position = int(book["NumBookinged"] or 0) + 1
                today = _today()
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                if loan:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id) -> tuple:
        sid, bid = self._clean_ids(student_id, book_id)
        try:
            with db_manager.transaction() as conn:
                if not release_reservation_in_tx(conn, sid, bid):
                    raise BusinessRuleError("No reservation was found for this book.")
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, "Reservation cancelled."

    def get_user_loans(self, student_id):
        """Return currently borrowed items, reservations and past records for a user."""
        sid = (student_id or "").strip()
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName, b.Auth FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.BookId",
                (sid,),
            )
        except DatabaseError:
            return None
        current, reservations, history = [], [], []
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                row["DueDate"] = compute_due_date(row["BorrowTime"])
                row["Overdue"] = "Yes" if is_overdue(row["BorrowTime"]) else "No"
                current.append(row)
            elif int(row["BookingState"] or 0) > 0:
                reservations.append(row)
            elif row["ReturnTime"]:
                history.append(row)
        return {"current": current, "reservations": reservations, "history": history}

    def get_ready_reservations(self, student_id) -> list:
        """Reservations at the head of the queue whose book is now available."""
        sid = (student_id or "").strip()
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BookingState > 0 AND b.NumCanBorrow > 0 "
                "AND ub.BookingState = (SELECT MIN(u2.BookingState) FROM user_book u2 "
                "WHERE u2.BookId = ub.BookId AND u2.BookingState > 0)",
                (sid,),
            )
        except DatabaseError:
            return []

    def list_active_loans(self) -> list:
        """All current loans across users (for administrators)."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
            )
        except DatabaseError:
            return []
        for row in rows:
            row["DueDate"] = compute_due_date(row["BorrowTime"])
            row["Overdue"] = "Yes" if is_overdue(row["BorrowTime"]) else "No"
        return rows

    def list_reservation_queues(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState, ub.StudentId, u.Name FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
