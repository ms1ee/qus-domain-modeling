"""Circulation service: borrowing, returning, reserving and circulation queries."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_all, guarded, renumber_queue
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _today():
    return date.today().isoformat()


def _parse_date(value):
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def due_date_of(borrow_time):
    """Return the due date string for a loan that started on borrow_time."""
    parsed = _parse_date(borrow_time)
    if parsed is None:
        return "-"
    return (parsed + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time, today=None):
    """Return True when the loan period starting at borrow_time has expired."""
    parsed = _parse_date(borrow_time)
    if parsed is None:
        return False
    return (today or date.today()) > parsed + timedelta(days=LOAN_PERIOD_DAYS)


class BorrowService:
    """Borrowing, returning and reservation queue management.

    Model: NumStorage is the shelf stock; NumCanBorrow is the number of copies that
    can be borrowed right now. Borrowing decreases both by 1 and returning increases
    both by 1. Copies on loan are counted from active loan records, so the total
    number of copies is NumStorage plus the active loans of the book.
    """

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def borrow_book(self, student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        student_key, book_key = str(student_id).strip(), str(book_id).strip()
        with db_manager.transaction() as conn:
            if not fetch_all(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_key,)):
                return False, "User not found."
            book_rows = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (book_key,))
            if not book_rows:
                return False, "Book not found."
            book = book_rows[0]
            existing = fetch_all(
                conn,
                "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND (BorrowState = 1 OR BookingState > 0)",
                (student_key, book_key),
            )
            if existing:
                if existing[0]["BorrowState"]:
                    return False, "You have already borrowed this book."
                return False, (f"You already have a reservation for this book "
                               f"(queue number {existing[0]['BookingState']}).")
            active = fetch_all(
                conn,
                "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (student_key,),
            )[0]["total"]
            if active >= MAX_BORROW_LIMIT:
                return False, (f"Borrow limit reached: you may hold at most {MAX_BORROW_LIMIT} books "
                               "at a time. Return a book first.")
            if book["NumCanBorrow"] <= 0:
                return False, (f"Insufficient stock: all copies of '{book['BookName']}' are on loan. "
                               "You can reserve it instead.")
            cursor = conn.execute(
                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumCanBorrow > 0",
                (book_key,),
            )
            if cursor.rowcount != 1:
                return False, "Insufficient stock: no copy is available right now."
            today = _today()
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (student_key, book_key, today),
            )
            remaining = book["NumCanBorrow"] - 1
        log_operation("borrow", student_key, f"Borrowed {book_key}")
        return True, (f"Borrowed '{book['BookName']}' (ID: {book_key}). Borrow date: {today}, "
                      f"due date: {due_date_of(today)}. Available copies remaining: {remaining}.")

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def return_book(self, student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        student_key, book_key = str(student_id).strip(), str(book_id).strip()
        with db_manager.transaction() as conn:
            loans = fetch_all(
                conn,
                "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime, id LIMIT 1",
                (student_key, book_key),
            )
            if not loans:
                return False, "No active loan of this book was found for this account."
            book_rows = fetch_all(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_key,))
            if not book_rows:
                return False, "Book not found."
            title = book_rows[0]["BookName"]
            today = _today()
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                (today, loans[0]["id"]),
            )
            heads = fetch_all(
                conn,
                "SELECT id, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState, id LIMIT 1",
                (book_key,),
            )
            if heads:
                head = heads[0]
                conn.execute(
                    "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                    (today, head["id"]),
                )
                renumber_queue(conn, book_key)
                assigned = head["StudentId"]
            else:
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_key,),
                )
                assigned = None
        log_operation("return", student_key, f"Returned {book_key}")
        if assigned is not None:
            log_system_event("reservation", f"Book {book_key} assigned to {assigned} from the queue")
            return True, (f"Returned '{title}' on {today}. The copy was automatically assigned to the next "
                          f"user in the reservation queue ({assigned}).")
        return True, f"Returned '{title}' successfully. Return date: {today}. Stock increased by 1."

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def reserve_book(self, student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        student_key, book_key = str(student_id).strip(), str(book_id).strip()
        with db_manager.transaction() as conn:
            if not fetch_all(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_key,)):
                return False, "User not found."
            book_rows = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (book_key,))
            if not book_rows:
                return False, "Book not found."
            book = book_rows[0]
            existing = fetch_all(
                conn,
                "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND (BorrowState = 1 OR BookingState > 0)",
                (student_key, book_key),
            )
            if existing:
                if existing[0]["BorrowState"]:
                    return False, "You have already borrowed this book."
                return False, (f"You already have a reservation for this book "
                               f"(queue number {existing[0]['BookingState']}).")
            if book["NumCanBorrow"] > 0:
                return False, "Copies are currently available. Please borrow the book instead."
            on_loan = fetch_all(
                conn,
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                (book_key,),
            )[0]["c"]
            total_copies = book["NumStorage"] + on_loan
            queued = book["NumBookinged"]
            if queued >= total_copies:
                return False, "The reservation queue for this book is full."
            position = queued + 1
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (student_key, book_key, _today(), position),
            )
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_key,),
            )
        log_operation("reserve", student_key, f"Reserved {book_key} at queue {position}")
        return True, (f"Reservation successful for '{book['BookName']}'. "
                      f"Your queue number is {position}.")

    @guarded(lambda: None)
    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for a user."""
        key = _clean(student_id)
        if key is None:
            return None
        rows = db_manager.execute_query(
            "SELECT ub.id, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime, ub.id",
            (key,),
        )
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            if row["BorrowState"]:
                row["DueDate"] = due_date_of(row["BorrowTime"])
                row["Overdue"] = "YES" if is_overdue(row["BorrowTime"]) else "no"
                result["borrowed"].append(row)
            elif row["BookingState"] and row["BookingState"] > 0:
                result["reserved"].append(row)
            else:
                result["history"].append(row)
        return result

    @guarded(lambda: None)
    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None."""
        key = _clean(book_id)
        if key is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (key,))
        if not rows:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id",
            (key,),
        )
        for loan in loans:
            loan["DueDate"] = due_date_of(loan["BorrowTime"])
            loan["Overdue"] = "YES" if is_overdue(loan["BorrowTime"]) else "no"
        reservations = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (key,),
        )
        return {"book": rows[0], "loans": loans, "reservations": reservations}

    @guarded(lambda: [])
    def get_all_active_loans(self):
        """Return all current loans with borrower, title, due date and overdue flag."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id"
        )
        for row in rows:
            row["DueDate"] = due_date_of(row["BorrowTime"])
            row["Overdue"] = "YES" if is_overdue(row["BorrowTime"]) else "no"
        return rows


borrow_service = BorrowService()
