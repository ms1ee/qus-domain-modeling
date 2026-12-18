"""Circulation service: borrowing, returning, reservations and circulation queries."""
import datetime

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services.auth_service import auth_service
from services.book_service import renumber_queue
from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_all, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


def _today() -> datetime.date:
    return datetime.date.today()


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    def _check_identity(self, student_id):
        current = auth_service.current_user
        if current is None:
            return "Authentication required: please log in before using circulation functions."
        if current.student_id != student_id and not current.is_admin:
            return "You can only perform circulation operations on your own account."
        return None

    def _validate_ids(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return msg
        return None

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        error = self._check_identity(student_id) or self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user_row = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if user_row is None:
                    return False, "User account not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                if book["NumCanBorrow"] <= 0:
                    return False, (f"Insufficient stock: '{title}' has no copies available. "
                                   "You can reserve it instead.")
                existing = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                )
                if existing is not None and existing["BorrowState"] == 1:
                    return False, f"You have already borrowed '{title}'."
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                )["total"]
                limit = MAX_BORROW_ADMIN if user_row["IsAdmin"] else MAX_BORROW_USER
                if active >= limit:
                    return False, (f"Borrowing limit reached: you may hold at most {limit} books at a time. "
                                   "Return a book first.")
                borrow_date = _today().isoformat()
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (book_id,),
                )
                if existing is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (borrow_date, student_id, book_id),
                    )
                    if existing["BookingState"] > 0:
                        conn.execute(
                            "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                            (book_id,),
                        )
                        renumber_queue(conn, book_id)
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, borrow_date),
                    )
        except Exception as exc:
            log_error("borrow_book", str(exc))
            return False, DB_ERROR_MESSAGE
        due = _today() + datetime.timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow_book", student_id, f"Borrowed book {book_id}")
        return True, (f"Book '{title}' borrowed successfully. Borrow date: {borrow_date}, "
                      f"due date: {due.isoformat()}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        error = self._check_identity(student_id) or self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                loan = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                )
                if loan is None:
                    return False, "No active loan of this book was found for this account."
                return_date = _today().isoformat()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (return_date, student_id, book_id),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                next_reader = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (book_id,),
                )
        except Exception as exc:
            log_error("return_book", str(exc))
            return False, DB_ERROR_MESSAGE
        message = f"Book {book_id} returned successfully on {return_date}. Stock has been updated."
        if next_reader is not None:
            message += f" Next reader in the reservation queue: {next_reader['StudentId']} (notified)."
            log_operation("reservation_notify", next_reader["StudentId"], f"Book {book_id} is available")
        log_operation("return_book", student_id, f"Returned book {book_id}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        error = self._check_identity(student_id) or self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)) is None:
                    return False, "User account not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                if book["NumCanBorrow"] > 0:
                    return False, f"'{title}' is currently available. Please borrow it directly."
                existing = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                )
                if existing is not None and existing["BorrowState"] == 1:
                    return False, f"You currently have '{title}' on loan."
                if existing is not None and existing["BookingState"] > 0:
                    return False, (f"You are already in the reservation queue for '{title}' "
                                   f"(queue number {existing['BookingState']}).")
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue for this book is full."
                position = book["NumBookinged"] + 1
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (book_id,),
                )
                if existing is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, student_id, book_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, _today().isoformat(), position),
                    )
        except Exception as exc:
            log_error("reserve_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("reserve_book", student_id, f"Reserved book {book_id} at queue {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (bool success, str message)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        error = self._check_identity(student_id) or self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                existing = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0",
                    (student_id, book_id),
                )
                if existing is None:
                    return False, "You have no reservation for this book."
                conn.execute(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                    (book_id,),
                )
                renumber_queue(conn, book_id)
        except Exception as exc:
            log_error("cancel_reservation", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("cancel_reservation", student_id, f"Cancelled reservation for {book_id}")
        return True, "Your reservation has been cancelled."

    def _annotate_loans(self, rows) -> list:
        today = _today()
        for row in rows:
            borrow_date = datetime.date.fromisoformat(str(row["BorrowTime"]))
            due = borrow_date + datetime.timedelta(days=LOAN_PERIOD_DAYS)
            row["DueDate"] = due.isoformat()
            row["Overdue"] = "Yes" if today > due else "No"
        return rows

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'history': [...], 'reservations': [...]} or None on error."""
        student_id = clean_text(student_id)
        try:
            borrowed = fetch_all(
                db_manager.execute_query and None or None, "SELECT 1", ()
            ) if False else db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BorrowTime FROM user_book u JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime",
                (student_id,),
            )
            history = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BorrowTime, u.ReturnTime FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.StudentId = ? AND u.BorrowState = 0 "
                "AND u.ReturnTime IS NOT NULL ORDER BY u.ReturnTime DESC",
                (student_id,),
            )
            reservations = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BookingState AS QueueNumber FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.StudentId = ? AND u.BorrowState = 0 "
                "AND u.BookingState > 0 ORDER BY u.BookingState",
                (student_id,),
            )
        except Exception as exc:
            log_error("get_user_records", str(exc))
            return None
        return {
            "borrowed": self._annotate_loans(borrowed),
            "history": history,
            "reservations": reservations,
        }

    def list_active_loans(self) -> list:
        """All active loans with user and book details."""
        try:
            rows = db_manager.execute_query(
                "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime"
            )
        except Exception as exc:
            log_error("list_active_loans", str(exc))
            return []
        return self._annotate_loans(rows)

    def list_overdue_loans(self) -> list:
        return [row for row in self.list_active_loans() if row["Overdue"] == "Yes"]

    def list_reservations(self) -> list:
        """All pending reservations, grouped by book in queue order."""
        try:
            return db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BookingState AS QueueNumber, u.StudentId FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 0 AND u.BookingState > 0 "
                "ORDER BY u.BookId, u.BookingState"
            )
        except Exception as exc:
            log_error("list_reservations", str(exc))
            return []

    def get_book_circulation(self, book_id) -> list:
        """Circulation records of one book (borrowers, history and reservations)."""
        try:
            return db_manager.execute_query(
                "SELECT StudentId, BorrowTime, ReturnTime, BorrowState, BookingState FROM user_book "
                "WHERE BookId = ? ORDER BY BorrowTime",
                (clean_text(book_id),),
            )
        except Exception as exc:
            log_error("get_book_circulation", str(exc))
            return []


borrow_service = BorrowService()
