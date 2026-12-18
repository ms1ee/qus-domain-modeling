"""Circulation service: borrow, return, reserve and circulation records."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from models.entities import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."

RECORD_SQL = (
    "SELECT u.LoanId, u.StudentId, u.BookId, u.BorrowTime, u.ReturnTime, "
    "u.BorrowState, u.BookingState, b.BookName "
    "FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId"
)


def _clean(value):
    return "" if value is None else str(value).strip()


def _today():
    return date.today().isoformat()


def _count(conn, sql, params=()):
    rows = db_manager.tx_query(conn, sql, params)
    return int(rows[0]["cnt"]) if rows else 0


def _is_overdue(borrow_time, reference=None):
    try:
        borrowed = date.fromisoformat(str(borrow_time)[:10])
    except (TypeError, ValueError):
        return False
    reference = reference or date.today()
    return (reference - borrowed).days > LOAN_PERIOD_DAYS


def _format_record(row):
    borrow_state = int(row.get("BorrowState") or 0)
    queue_no = int(row.get("BookingState") or 0)
    borrow_time = row.get("BorrowTime")
    due_date = None
    try:
        due_date = (date.fromisoformat(str(borrow_time)[:10]) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
    except (TypeError, ValueError):
        due_date = None
    if queue_no > 0:
        category, status = "reservations", f"Reserved (queue #{queue_no})"
    elif borrow_state == 1:
        category = "borrowed"
        status = "Overdue" if _is_overdue(borrow_time) else "Borrowed"
    else:
        category, status = "history", "Returned"
    return {
        "loan_id": row.get("LoanId"),
        "student_id": row.get("StudentId"),
        "book_id": row.get("BookId"),
        "book_name": row.get("BookName") or "-",
        "borrow_time": borrow_time,
        "return_time": row.get("ReturnTime") or "-",
        "due_date": due_date if category == "borrowed" else "-",
        "status": status,
        "queue_no": queue_no,
        "category": category,
    }


class BorrowService:
    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (success, message)."""
        sid, bid = _clean(student_id), _clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        today = _today()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.tx_query(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID {sid} is not registered."
                rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book {bid} does not exist."
                book = Book.from_row(rows[0])
                if _count(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                                "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)):
                    return False, "You have already borrowed this book and have not returned it."
                active = _count(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                                      "WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if active >= MAX_BORROW_LIMIT:
                    return False, (f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books. "
                                   "Return a book before borrowing again.")
                own_reservation = db_manager.tx_query(
                    conn,
                    "SELECT LoanId FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                )
                if book.num_can_borrow <= 0:
                    return False, (f"Insufficient stock: no copies of '{book.book_name}' are available. "
                                   "You can reserve it instead.")
                if not own_reservation and book.num_can_borrow <= book.num_booking:
                    return False, ("All available copies are reserved for students in the queue. "
                                   "Please reserve this book instead.")
                if own_reservation:
                    db_manager.tx_update(conn, "DELETE FROM user_book WHERE LoanId = ?",
                                         (own_reservation[0]["LoanId"],))
                    db_manager.tx_update(
                        conn,
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 "
                        "THEN NumBookinged - 1 ELSE 0 END WHERE BookId = ?",
                        (bid,),
                    )
                db_manager.tx_update(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book.book_name
                remaining_quota = MAX_BORROW_LIMIT - active - 1
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("borrow", sid, f"book_id={bid}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}) borrowed on {today}, due {due}. "
                      f"Remaining borrowing quota: {remaining_quota}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed copy and notify the next reservation in the queue."""
        sid, bid = _clean(student_id), _clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        today = _today()
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.tx_query(
                    conn,
                    "SELECT LoanId, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY LoanId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    return False, "No active loan was found for this student and book."
                loan = loans[0]
                book_rows = db_manager.tx_query(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = book_rows[0]["BookName"] if book_rows else bid
                db_manager.tx_update(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE LoanId = ?",
                    (today, loan["LoanId"]),
                )
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumCanBorrow = CASE WHEN NumCanBorrow < NumStorage "
                    "THEN NumCanBorrow + 1 ELSE NumStorage END, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                head = db_manager.tx_query(
                    conn,
                    "SELECT StudentId, BookingState FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState, LoanId LIMIT 1",
                    (bid,),
                )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        overdue = _is_overdue(loan["BorrowTime"], date.fromisoformat(today))
        message = f"Return successful! '{title}' (ID: {bid}) returned on {today}."
        if overdue:
            message += " Note: the book was returned after the loan period (overdue)."
        if head:
            message += (f" Reservation notice: student {head[0]['StudentId']} "
                        f"(queue #{head[0]['BookingState']}) can now collect this book.")
            log_operation("reservation_notify", head[0]["StudentId"], f"book_id={bid}")
        log_operation("return", sid, f"book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid = _clean(student_id), _clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        today = _today()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.tx_query(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID {sid} is not registered."
                rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book {bid} does not exist."
                book = Book.from_row(rows[0])
                if book.num_can_borrow > 0:
                    return False, "This book is currently available. Please borrow it directly."
                if book.num_storage <= 0:
                    return False, "This book has no copies in stock, so it cannot be reserved."
                if book.num_booking >= book.num_storage:
                    return False, (f"The reservation queue is full (maximum {book.num_storage}, "
                                   "equal to the stock quantity).")
                if _count(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                                "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)):
                    return False, "You already have this book on loan."
                existing = db_manager.tx_query(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                )
                if existing:
                    return False, (f"You are already in the reservation queue "
                                   f"(queue number {existing[0]['BookingState']}).")
                max_row = db_manager.tx_query(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS mx FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                )
                queue_no = int(max_row[0]["mx"]) + 1
                db_manager.tx_update(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, queue_no),
                )
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book.book_name
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("reserve", sid, f"book_id={bid}, queue={queue_no}")
        return True, f"Reservation successful for '{title}'. Your queue number is {queue_no}."

    def get_user_records(self, student_id):
        """Return currently borrowed items, reservations and past returns for one user."""
        sid = _clean(student_id)
        try:
            rows = db_manager.execute_query(RECORD_SQL + " WHERE u.StudentId = ? ORDER BY u.LoanId DESC", (sid,))
        except DatabaseError:
            rows = []
        records = [_format_record(row) for row in rows]
        return {
            "borrowed": [r for r in records if r["category"] == "borrowed"],
            "reservations": [r for r in records if r["category"] == "reservations"],
            "history": [r for r in records if r["category"] == "history"],
        }

    def get_active_loans(self):
        """All currently borrowed items across users (administrator view)."""
        try:
            rows = db_manager.execute_query(
                RECORD_SQL + " WHERE u.BorrowState = 1 AND u.BookingState = 0 ORDER BY u.BorrowTime, u.LoanId"
            )
        except DatabaseError:
            return []
        return [_format_record(row) for row in rows]


borrow_service = BorrowService()
