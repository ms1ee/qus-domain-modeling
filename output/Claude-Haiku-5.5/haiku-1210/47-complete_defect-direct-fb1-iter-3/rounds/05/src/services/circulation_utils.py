"""Shared circulation helpers: dates, overdue checks, reservation queue maintenance."""
import datetime

from config.settings import LOAN_PERIOD_DAYS


def today_str():
    return datetime.date.today().isoformat()


def parse_date(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def due_date_str(borrow_time):
    borrowed = parse_date(borrow_time)
    if borrowed is None:
        return None
    return (borrowed + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time):
    due = due_date_str(borrow_time)
    if due is None:
        return False
    return datetime.date.today() > datetime.date.fromisoformat(due)


def current_actor():
    """Return the logged-in student ID, or 'system' when nobody is logged in."""
    from services.auth_service import auth_service  # lazy import avoids circular dependency
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def refresh_reserved_count(conn, book_id):
    """Recalculate NumBookinged from the queued reservations of a book."""
    conn.execute(
        "UPDATE book SET NumBookinged = (SELECT COUNT(*) FROM user_book "
        "WHERE user_book.BookId = book.BookId AND user_book.BookingState > 0) "
        "WHERE BookId = ?",
        (book_id,),
    )


def renumber_queue(conn, book_id):
    """Assign consecutive queue numbers 1..n to queued reservations, then refresh the count."""
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState, RecordId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                     (position, row["RecordId"]))
    refresh_reserved_count(conn, book_id)
