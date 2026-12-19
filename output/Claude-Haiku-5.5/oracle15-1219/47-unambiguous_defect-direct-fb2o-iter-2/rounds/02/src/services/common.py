"""Shared helpers for services: text cleaning, transactions and queue maintenance."""
from utils.database import DatabaseError, db_manager
from utils.logger import log_error

DB_FAILURE_MSG = "Database error; no changes were saved."


def text(value):
    """Return a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


def optional(value):
    """Return a stripped string, or None when empty."""
    t = text(value)
    return t if t else None


def run_transaction(operation, func, *args):
    """Run func(conn, *args) inside a transaction. func must return (bool, str)."""
    try:
        with db_manager.transaction() as conn:
            return func(conn, *args)
    except DatabaseError:
        return False, DB_FAILURE_MSG
    except Exception as exc:
        log_error(operation, f"{type(exc).__name__}: {exc}")
        return False, "Unexpected error; no changes were saved."


def count_rows(conn, sql, params=()):
    """Run a COUNT query on an open connection and return an int."""
    row = conn.execute(sql, params).fetchone()
    return int(row[0] or 0) if row is not None else 0


def renumber_queue(conn, book_id):
    """Make reservation queue positions contiguous (1..n) and sync the book's reservation count."""
    rows = conn.execute(
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY BookingState",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
            (position, row["StudentId"], book_id),
        )
    conn.execute("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), book_id))
