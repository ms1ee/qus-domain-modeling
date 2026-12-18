"""Circulation service: borrowing, returning, reservation queue and loan queries."""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


def _to_date(text):
    return datetime.strptime(str(text), "%Y-%m-%d").date()


def _annotate_loan(row):
    data = dict(row)
    due = _to_date(data["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS)
    data["DueDate"] = due.isoformat()
    data["Status"] = "OVERDUE" if date.today() > due else "ON LOAN"
    return data


class BorrowService:
    """Implements borrowing, returning and reserving. Each operation runs in a single transaction."""

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return message
        return None

    @staticmethod
    def _verify_identity(student_id):
        current = auth_service.current_user
        if current is not None and current.get("StudentId") != student_id and not auth_service.is_admin():
            return "Identity verification failed: you can only manage books for your own student ID."
        return None

    @staticmethod
    def _clear_reservation(conn, book_id, student_id, position):
        """Remove a user from the reservation queue and shift later positions forward."""
        conn.execute(
            "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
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

    def borrow_book(self, student_id, book_id):
        student_id = _text(student_id)
        book_id = _text(book_id)

        # Authentication check: a logged-in session is required before borrowing.
        if not auth_service.is_logged_in():
            return False, "Please log in before borrowing books."

        error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        identity_error = self._verify_identity(student_id)
        if identity_error:
            return False, identity_error

        today = date.today()
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,)).fetchone()
                if user is None:
                    return False, "Identity verification failed: student ID is not registered."
                is_admin = int(user["IsAdmin"] or 0) == 1

                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if book is None:
                    return False, f"Book '{book_id}' does not exist."

                record = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                ).fetchone()
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, "You have already borrowed this book. Return it before borrowing it again."

                # Quantity limit check (administrators have a higher limit).
                active = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
                ).fetchone()["cnt"]
                limit = BORROW_LIMITS["admin" if is_admin else "user"]
                if active >= limit:
                    return False, f"Borrowing limit reached ({active}/{limit}). Return a book before borrowing another."

                # Stock check.
                if int(book["NumCanBorrow"] or 0) <= 0:
                    return False, (f"Insufficient stock for '{book['BookName']}'. "
                                   "You can reserve it to join the queue.")

                position = int(record["BookingState"] or 0) if record is not None else 0
                if position > 0:
                    self._clear_reservation(conn, book_id, student_id, position)

                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today.isoformat()),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), student_id, book_id),
                    )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                title = book["BookName"]
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."

        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", student_id, f"Borrowed '{book_id}'")
        return True, f"Borrowing successful! '{title}' is due on {due.isoformat()}."

    def return_book(self, student_id, book_id):
        student_id = _text(student_id)
        book_id = _text(book_id)
        error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        identity_error = self._verify_identity(student_id)
        if identity_error:
            return False, identity_error

        today = date.today()
        notice = ""
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                ).fetchone()
                if record is None:
                    return False, "No active loan was found for this student and book."
                if today < _to_date(record["BorrowTime"]):
                    return False, "Return date cannot be earlier than the borrow date."

                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), student_id, book_id),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()
                title = book["BookName"] if book else book_id

                nxt = conn.execute(
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState ASC LIMIT 1",
                    (book_id,),
                ).fetchone()
                if nxt is not None:
                    self._clear_reservation(conn, book_id, nxt["StudentId"], int(nxt["BookingState"]))
                    notice = (f" Reserved user {nxt['StudentId']} is next in the queue and has been notified "
                              "that the book is ready to borrow.")
                    log_operation("NOTIFY", nxt["StudentId"], f"'{book_id}' is available for borrowing")
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."

        log_operation("RETURN", student_id, f"Returned '{book_id}'")
        return True, f"Return successful! '{title}' was returned on {today.isoformat()}.{notice}"

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns a message including the queue number."""
        student_id = _text(student_id)
        book_id = _text(book_id)
        error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        identity_error = self._verify_identity(student_id)
        if identity_error:
            return False, identity_error

        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone() is None:
                    return False, "Identity verification failed: student ID is not registered."
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if book is None:
                    return False, f"Book '{book_id}' does not exist."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "This book is currently available. Please borrow it instead of reserving."

                record = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                ).fetchone()
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, "You have already borrowed this book."
                if record is not None and int(record["BookingState"] or 0) > 0:
                    return False, f"You are already in the reservation queue (queue number {record['BookingState']})."

                loaned = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
                ).fetchone()["cnt"]
                total = int(book["NumStorage"] or 0) + loaned
                if int(book["NumBookinged"] or 0) >= total:
                    return False, "The reservation queue is full for this book."

                max_position = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) AS mx FROM user_book WHERE BookId = ?", (book_id,)
                ).fetchone()["mx"]
                position = int(max_position) + 1

                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, NULL, NULL, 0, ?)",
                        (student_id, book_id, position),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, student_id, book_id),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                title = book["BookName"]
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."

        log_operation("RESERVE", student_id, f"Reserved '{book_id}' at queue position {position}")
        return True, f"Reservation successful! You are in the queue for '{title}' with queue number {position}."

    def get_user_history(self, student_id):
        """Return current loans, returned records and reservations for a user, or None on error."""
        sid = _text(student_id)
        try:
            current = db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, b.Auth, ub.BorrowTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime",
                (sid,),
            )
            returned = db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BorrowState = 0 "
                "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC",
                (sid,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNumber, ub.BookId, b.BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BookingState > 0 "
                "ORDER BY ub.BookId",
                (sid,),
            )
        except DatabaseError as exc:
            log_error("get_user_history", str(exc))
            return None
        return {
            "borrowing": [_annotate_loan(row) for row in current],
            "returned": returned,
            "reservations": reservations,
        }

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
            )
        except DatabaseError:
            return []
        return [_annotate_loan(row) for row in rows]

    def get_overdue_loans(self):
        return [row for row in self.get_all_active_loans() if row["Status"] == "OVERDUE"]

    def get_all_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNumber, ub.BookId, b.BookName, ub.StudentId FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0 "
                "ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
