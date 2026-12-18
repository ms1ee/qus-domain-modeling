"""Shared circulation helpers used by several services."""
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from utils.database import fetch_one


def today_str():
    return date.today().isoformat()


def parse_date(value):
    """Parse a YYYY-MM-DD string into a date, or return None."""
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def due_date_of(borrow_time):
    start = parse_date(borrow_time)
    if start is None:
        return "-"
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time, today=None):
    start = parse_date(borrow_time)
    if start is None:
        return False
    today = today or date.today()
    return today > start + timedelta(days=LOAN_PERIOD_DAYS)


def borrow_limit_for(is_admin):
    return BORROW_LIMITS["admin" if is_admin else "user"]


def get_user_row(conn, student_id):
    return fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))


def get_book_row(conn, book_id):
    return fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))


def count_active_loans(conn, student_id):
    row = fetch_one(
        conn,
        "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
        (student_id,),
    )
    return int(row["n"])


def count_book_loans(conn, book_id):
    row = fetch_one(
        conn,
        "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ? AND BorrowState = 1",
        (book_id,),
    )
    return int(row["n"])


def release_reservation(conn, student_id, book_id):
    """Remove a reader from the reservation queue and shift later positions up.

    Returns True if the reader was queued.
    """
    row = fetch_one(
        conn,
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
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
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    return True
