"""Circulation services: borrowing, returning, reserving and circulation queries."""
import datetime

from config import settings
from services.auth_service import auth_service
from services.book_service import book_service
from services.operator import current_operator  # noqa: F401 (kept for consistent audit imports)
from utils.database import DB_ERRORS, DB_ERROR_MESSAGE, BusinessRuleError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def today_str():
    return datetime.date.today().isoformat()


def due_date_for(borrow_time):
    try:
        start = datetime.date.fromisoformat(str(borrow_time)[:10])
    except ValueError:
        return None
    return (start + datetime.timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time):
    due = due_date_for(borrow_time)
    return due is not None and due < today_str()


def _fetch_one(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()


class BorrowService:
    def _check_identity(self, student_id):
        user = auth_service.current_user
        if user is None:
            return False, "Authentication required: please log in before using circulation functions."
        if student_id != user["StudentId"] and not user["IsAdmin"]:
            return False, "You can only manage your own borrowing records."
        return True, ""

    def _run(self, action, student_id, book_id, body):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                result = body(conn)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS as exc:
            log_error(action, str(exc))
            return False, DB_ERROR_MESSAGE
        return True, result

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        def body(conn):
            user = _fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?",
                              (student_id,))
            if user is None:
                raise BusinessRuleError("User account not found.")
            book = _fetch_one(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?",
                              (book_id,))
            if book is None:
                raise BusinessRuleError("Book not found.")
            if book["NumCanBorrow"] <= 0:
                raise BusinessRuleError(
                    f"'{book['BookName']}' is out of stock. Use the reserve function to join the queue.")
            existing = _fetch_one(
                conn, "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                (student_id, book_id))
            if existing is not None and existing["BorrowState"] == 1:
                raise BusinessRuleError("You have already borrowed this book.")
            if existing is not None and existing["BookingState"] > 0:
                raise BusinessRuleError(
                    f"You already hold reservation queue number {existing['BookingState']} for this book.")
            limit = settings.BORROW_LIMITS["admin" if user["IsAdmin"] else "user"]
            count = _fetch_one(
                conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (student_id,))["c"]
            if count >= limit:
                raise BusinessRuleError(f"Borrowing limit reached: you may hold at most {limit} books.")
            today = today_str()
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1 WHERE BookId = ?", (book_id,))
            if existing is not None:
                conn.execute(
                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0 "
                    "WHERE StudentId = ? AND BookId = ?", (today, student_id, book_id))
            else:
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)", (student_id, book_id, today))
            due = due_date_for(today)
            log_operation("book borrow", student_id, f"book_id={book_id}; due={due}")
            return f"Borrowed '{book['BookName']}' successfully. Please return it by {due}."
        return self._run("book borrow", student_id, book_id, body)

    def return_book(self, student_id, book_id):
        """Return a borrowed book; the reservation queue is processed automatically."""
        def body(conn):
            record = _fetch_one(
                conn, "SELECT BorrowState FROM user_book WHERE StudentId = ? AND BookId = ?",
                (student_id, book_id))
            if record is None or record["BorrowState"] != 1:
                raise BusinessRuleError("You have not borrowed this book.")
            book = _fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
            if book is None:
                raise BusinessRuleError("Book not found.")
            today = today_str()
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ? WHERE StudentId = ? AND BookId = ?",
                (today, student_id, book_id))
            conn.execute(
                "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage) WHERE BookId = ?",
                (book_id,))
            message = f"Returned '{book['BookName']}' successfully on {today}."
            log_operation("book return", student_id, f"book_id={book_id}")
            head = _fetch_one(
                conn,
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState LIMIT 1", (book_id,))
            if head is not None:
                next_user = head["StudentId"]
                conn.execute(
                    "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL "
                    "WHERE StudentId = ? AND BookId = ?", (today, next_user, book_id))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > 0",
                    (book_id,))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1 "
                    "WHERE BookId = ?", (book_id,))
                log_operation("reservation fulfilled", next_user, f"book_id={book_id}")
                message += f" The book was passed to the next reserved user: {next_user}."
            return message
        return self._run("book return", student_id, book_id, body)

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        def body(conn):
            if _fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)) is None:
                raise BusinessRuleError("User account not found.")
            book = _fetch_one(
                conn, "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                (book_id,))
            if book is None:
                raise BusinessRuleError("Book not found.")
            existing = _fetch_one(
                conn, "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                (student_id, book_id))
            if existing is not None and existing["BorrowState"] == 1:
                raise BusinessRuleError("You are currently borrowing this book.")
            if existing is not None and existing["BookingState"] > 0:
                raise BusinessRuleError(
                    f"You are already in the reservation queue (number {existing['BookingState']}).")
            if book["NumCanBorrow"] > 0:
                raise BusinessRuleError("Copies are available now. Please borrow the book instead of reserving it.")
            if book["NumStorage"] <= 0 or book["NumBookinged"] >= book["NumStorage"]:
                raise BusinessRuleError("The reservation queue for this book is full.")
            position = book["NumBookinged"] + 1
            today = today_str()
            conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (book_id,))
            if existing is not None:
                conn.execute(
                    "UPDATE user_book SET BookingState = ?, BorrowTime = ? WHERE StudentId = ? AND BookId = ?",
                    (position, today, student_id, book_id))
            else:
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)", (student_id, book_id, today, position))
            log_operation("book reserve", student_id, f"book_id={book_id}; queue={position}")
            return f"Reserved '{book['BookName']}'. Your reservation queue number is {position}."
        return self._run("book reserve", student_id, book_id, body)

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (success, message)."""
        def body(conn):
            existing = _fetch_one(
                conn, "SELECT BookingState, ReturnTime FROM user_book WHERE StudentId = ? AND BookId = ?",
                (student_id, book_id))
            if existing is None or existing["BookingState"] <= 0:
                raise BusinessRuleError("You do not have a reservation for this book.")
            position = existing["BookingState"]
            if existing["ReturnTime"] is None:
                conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?",
                             (student_id, book_id))
            else:
                conn.execute(
                    "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id))
            conn.execute(
                "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                (book_id, position))
            conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (book_id,))
            log_operation("reservation cancel", student_id, f"book_id={book_id}")
            return "Your reservation has been cancelled."
        return self._run("reservation cancel", student_id, book_id, body)

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for a user."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName, b.Auth FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.BorrowTime DESC, ub.BookId", (student_id,))
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            if row["BorrowState"] == 1:
                overdue = is_overdue(row["BorrowTime"])
                result["borrowed"].append(dict(
                    row, DueDate=due_date_for(row["BorrowTime"]),
                    Status="OVERDUE" if overdue else "On loan"))
            elif row["BookingState"] > 0:
                result["reserved"].append(dict(row, QueueNumber=row["BookingState"]))
            else:
                result["history"].append(row)
        return result

    def get_book_status(self, book_id):
        """Return book details with current borrowers and reservation queue, or None."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        borrowers = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (book_id,))
        queue = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (book_id,))
        return {"book": book, "borrowers": borrowers, "queue": queue}

    def get_all_active_loans(self):
        """All current loans and reservations across the library (for administrators)."""
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 OR ub.BookingState > 0 ORDER BY ub.BorrowTime, ub.BookId")


borrow_service = BorrowService()
