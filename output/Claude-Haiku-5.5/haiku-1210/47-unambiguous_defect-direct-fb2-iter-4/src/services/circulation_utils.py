"""Shared circulation helpers: dates, due dates, overdue flags and reservation release."""
import datetime

from config.settings import LOAN_PERIOD_DAYS


def today_str() -> str:
    return datetime.date.today().isoformat()


def due_date_of(borrow_time) -> datetime.date:
    """Return the due date for a loan that started on borrow_time (YYYY-MM-DD)."""
    start = datetime.date.fromisoformat(str(borrow_time)[:10])
    return start + datetime.timedelta(days=LOAN_PERIOD_DAYS)


def enrich_loan(row: dict) -> dict:
    """Add DueDate and Overdue fields to a loan record."""
    try:
        due = due_date_of(row["BorrowTime"])
        row["DueDate"] = due.isoformat()
        row["Overdue"] = datetime.date.today() > due
    except (KeyError, TypeError, ValueError):
        row["DueDate"] = ""
        row["Overdue"] = False
    return row


def release_reservation(tx, student_id, book_id) -> bool:
    """Remove a user's reservation inside an open transaction and renumber the queue."""
    rows = tx.query(
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    if not rows or int(rows[0]["BookingState"] or 0) <= 0:
        return False
    position = int(rows[0]["BookingState"])
    tx.update(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    tx.update(
        "UPDATE user_book SET BookingState = BookingState - 1 "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    tx.update(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )
    return True
