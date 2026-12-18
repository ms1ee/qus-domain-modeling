"""Circulation logic: borrowing, returning, reserving, and circulation status queries."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT, RESERVATION_LIMIT
from services.auth_service import auth_service
from services.circulation_helpers import (
    active_loan_count,
    first_in_queue,
    has_active_loan,
    queue_entry,
    remove_reservation,
)
from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _parse_date(text):
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _annotate_loan(row, today):
    borrowed = _parse_date(row.get("BorrowTime"))
    due = borrowed + timedelta(days=LOAN_PERIOD_DAYS) if borrowed else None
    row["DueDate"] = due.isoformat() if due else None
    row["Overdue"] = "Yes" if due and today > due else "No"
    return row


class BorrowService:
    """Borrowing, returning and reservation workflows with transactional integrity."""

    def borrow_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise TransactionAbort("Student ID not found. Please register first.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise TransactionAbort("Book not found. Please check the book ID.")
                if has_active_loan(conn, sid, bid):
                    raise TransactionAbort("You already have this book on loan.")
                if active_loan_count(conn, sid) >= MAX_BORROW_LIMIT:
                    raise TransactionAbort(
                        f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books. "
                        "Return a book first."
                    )
                head = first_in_queue(conn, bid)
                if head is not None and head["StudentId"] != sid:
                    raise TransactionAbort(
                        "This book is held for the reservation queue and you are not first in line."
                    )
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise TransactionAbort(
                        "Insufficient stock: no copies are available. You may reserve this book instead."
                    )
                if head is not None:
                    remove_reservation(conn, sid, bid)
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
                remaining = active_loan_count(conn, sid)
                title = book["BookName"]
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid}")
        return True, (
            f"Borrowed '{title}' successfully. Borrow date: {today.isoformat()}, "
            f"due date: {due.isoformat()}. Active loans: {remaining}/{MAX_BORROW_LIMIT}."
        )

    def return_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT rowid AS rid, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY rowid LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise TransactionAbort("No active loan of this book was found for your account.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE rowid = ?",
                    (today.isoformat(), loan["rid"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                next_entry = first_in_queue(conn, bid)
                borrow_date = _parse_date(loan["BorrowTime"])
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        title = book["BookName"] if book else bid
        message = f"'{title}' returned successfully on {today.isoformat()}."
        if borrow_date and (today - borrow_date).days > LOAN_PERIOD_DAYS:
            late_days = (today - borrow_date).days - LOAN_PERIOD_DAYS
            message += f" The return is overdue by {late_days} day(s)."
        if next_entry is not None:
            log_operation("RESERVATION_NOTICE", next_entry["StudentId"], f"book={bid} is available")
            message += f" Notice: reader {next_entry['StudentId']} (first in queue) has been notified."
        log_operation("RETURN", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise TransactionAbort("Student ID not found. Please register first.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise TransactionAbort("Book not found. Please check the book ID.")
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise TransactionAbort("The book is currently available. Please borrow it instead.")
                if has_active_loan(conn, sid, bid):
                    raise TransactionAbort("You already have this book on loan.")
                existing = queue_entry(conn, sid, bid)
                if existing is not None:
                    raise TransactionAbort(
                        f"You are already in the reservation queue at position {existing['BookingState']}."
                    )
                waiting = int(book["NumBookinged"] or 0)
                if waiting >= RESERVATION_LIMIT:
                    raise TransactionAbort("The reservation queue for this book is full. Please try later.")
                position = waiting + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if not remove_reservation(conn, sid, bid):
                    raise TransactionAbort("No reservation for this book was found on your account.")
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVATION_CANCEL", sid, f"book={bid}")
        return True, "Reservation cancelled. The queue has been updated."

    def get_user_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'past': [...]} for a user."""
        result = {"current": [], "reservations": [], "past": []}
        try:
            rows = db_manager.execute_query(
                "SELECT ub.rowid AS record_id, ub.StudentId, ub.BookId, b.BookName AS BookName, "
                "ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.rowid DESC",
                (_clean(student_id),),
            )
        except DatabaseError:
            return result
        today = date.today()
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                result["current"].append(_annotate_loan(row, today))
            elif int(row["BookingState"] or 0) > 0:
                result["reservations"].append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "QueueNumber": row["BookingState"],
                    "BorrowTime": row["BorrowTime"],
                })
            else:
                result["past"].append(row)
        return result

    def get_book_status(self, book_id):
        """Return detailed book information with current loans and reservation queue, or None."""
        bid = _clean(book_id)
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not rows:
                return None
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (bid,),
            )
            queue = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookingState AS QueueNumber, ub.BorrowTime AS ReservedOn "
                "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        book = rows[0]
        status = "Available" if int(book["NumCanBorrow"] or 0) > 0 else "Out of stock"
        return {"book": book, "status": status, "loans": loans, "queue": queue}

    def get_active_loans(self, overdue_only=False):
        today = date.today()
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name AS UserName, ub.BookId, b.BookName AS BookName, ub.BorrowTime "
                "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            )
        except DatabaseError:
            return []
        loans = [_annotate_loan(row, today) for row in rows]
        if overdue_only:
            loans = [loan for loan in loans if loan["Overdue"] == "Yes"]
        return loans

    def get_reservation_queues(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName AS BookName, ub.StudentId, ub.BookingState AS QueueNumber "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
