"""Circulation service: borrowing, returning and reserving books."""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import TransactionAborted, db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator


def _today():
    return date.today().isoformat()


def _due_date(borrow_time):
    return (date.fromisoformat(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _check_ids(student_id, book_id):
    ok, msg = validator.validate_student_id(student_id)
    if not ok:
        return False, msg
    ok, msg = validator.validate_book_id(book_id)
    if not ok:
        return False, msg
    return True, ""


def _current_student_id():
    """Return the logged-in student ID regardless of the key spelling used in the session record."""
    user = auth_service.current_user
    if not user:
        return None
    for key in ("StudentId", "studentId", "student_id", "studentid"):
        if key in user and user[key] is not None:
            return str(user[key]).strip()
    return None


def _enrich_loan(row):
    due = date.fromisoformat(row["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS)
    row["DueDate"] = due.isoformat()
    row["Status"] = "OVERDUE" if date.today() > due else "ON LOAN"
    return row


class BorrowService:
    """Borrow, return and reservation business rules backed by transactions."""

    def borrow_book(self, student_id, book_id):
        ok, msg = _check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        bid = str(book_id).strip()

        # Authentication: a session must be active; non-admins may only borrow for their own account.
        if not auth_service.is_logged_in():
            return False, "You must be logged in to borrow books."
        if not auth_service.is_admin():
            current_sid = _current_student_id()
            if current_sid is not None and current_sid != sid:
                return False, "You can only borrow books for your own account."

        if user_service.get_user_by_id(sid) is None:
            return False, "Student ID not found."

        today = _today()
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAborted("Book ID not found.")
                title = book["BookName"]

                # Borrowing limit is checked first so the limit message is always reported when reached.
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )["c"]
                if active >= MAX_BORROW_LIMIT:
                    raise TransactionAborted(
                        f"Borrowing limit reached ({MAX_BORROW_LIMIT} books). Return a book before borrowing more."
                    )

                duplicate = fetch_one(
                    conn,
                    "SELECT LoanId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if duplicate is not None:
                    raise TransactionAborted("You already have this book on loan. Return it before borrowing again.")

                if book["NumCanBorrow"] <= 0:
                    raise TransactionAborted(
                        f"Insufficient stock for '{title}'. Use the reservation feature to join the queue."
                    )

                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, today),
                )
        except TransactionAborted as exc:
            return False, str(exc)
        except (sqlite3.Error, OSError) as exc:
            log_error("BORROW", f"{sid} {bid}: {exc}")
            return False, "A database error occurred. Please try again later."

        log_operation("BORROW", sid, f"book={bid}")
        return True, f"Borrow successful! '{title}' is due on {_due_date(today)}."

    def return_book(self, student_id, book_id):
        ok, msg = _check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = _today()
        notice = ""
        try:
            with db_manager.transaction() as conn:
                loan = fetch_one(
                    conn,
                    "SELECT LoanId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY LoanId LIMIT 1",
                    (sid, bid),
                )
                if loan is None:
                    raise TransactionAborted("No active loan of this book was found for this student ID.")
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = book["BookName"] if book else bid

                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE LoanId = ?",
                    (today, loan["LoanId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )

                # Process the reservation queue: the first waiting reservation is served next.
                head = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                if head is not None:
                    conn.execute("DELETE FROM user_book WHERE LoanId = ?", (head["LoanId"],))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                        (bid,),
                    )
                    notice = (f" Reservation queue: student {head['StudentId']} has been notified that "
                              f"the book is ready to borrow.")
        except TransactionAborted as exc:
            return False, str(exc)
        except (sqlite3.Error, OSError) as exc:
            log_error("RETURN", f"{sid} {bid}: {exc}")
            return False, "A database error occurred. Please try again later."

        log_operation("RETURN", sid, f"book={bid}")
        return True, f"Return successful! '{title}' has been returned.{notice}"

    def reserve_book(self, student_id, book_id):
        ok, msg = _check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        if user_service.get_user_by_id(sid) is None:
            return False, "Student ID not found."

        today = _today()
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAborted("Book ID not found.")
                title = book["BookName"]

                if book["NumCanBorrow"] > 0:
                    raise TransactionAborted(
                        f"'{title}' is currently available. Borrow it directly instead of reserving."
                    )
                existing = fetch_one(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is not None:
                    raise TransactionAborted(
                        f"You are already in the reservation queue (queue number {existing['BookingState']})."
                    )
                on_loan = fetch_one(
                    conn,
                    "SELECT LoanId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if on_loan is not None:
                    raise TransactionAborted("You currently have this book on loan.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise TransactionAborted(f"The reservation queue for '{title}' is full.")

                queue_number = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, today, queue_number),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except TransactionAborted as exc:
            return False, str(exc)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESERVE", f"{sid} {bid}: {exc}")
            return False, "A database error occurred. Please try again later."

        log_operation("RESERVE", sid, f"book={bid} queue={queue_number}")
        return True, f"Reservation successful for '{title}'. Your queue number is {queue_number}."

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a user."""
        sid = "" if student_id is None else str(student_id).strip()
        rows = db_manager.execute_query(
            "SELECT ub.LoanId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.LoanId DESC",
            (sid,),
        )
        borrowed, reservations, history = [], [], []
        for row in rows:
            if row["BorrowState"] == 1:
                borrowed.append(_enrich_loan(row))
            elif row["BookingState"] > 0:
                row["QueueNumber"] = row["BookingState"]
                reservations.append(row)
            else:
                history.append(row)
        return {"borrowed": borrowed, "reservations": reservations, "history": history}

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name AS UserName, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId"
        )
        return [_enrich_loan(row) for row in rows]

    def get_active_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name AS UserName, ub.BookId, b.BookName, "
            "ub.BookingState AS QueueNumber, ub.BorrowTime AS RequestDate "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
