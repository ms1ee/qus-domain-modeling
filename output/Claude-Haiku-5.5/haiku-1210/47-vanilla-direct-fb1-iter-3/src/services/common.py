"""Shared helpers for the service layer: query helpers, reservation queue and inventory maintenance."""


def has_value(value):
    """Return True when a value is present and not blank."""
    return value is not None and str(value).strip() != ""


def clean_value(value):
    """Return the stripped string, or None for blank values."""
    return str(value).strip() if has_value(value) else None


def current_actor():
    """Return the student ID of the logged-in user, or 'system'."""
    from services.auth_service import auth_service  # imported lazily to avoid circular imports
    return auth_service.current_student_id() or "system"


def fetch_all(conn, sql, params=()):
    """Run a query on an open connection and return all rows as dictionaries."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a query on an open connection and return one row as a dictionary, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def count_active_loans(conn, book_id):
    """Number of copies of a book currently on loan."""
    return fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                     (book_id,))["c"]


def count_reservations(conn, book_id):
    """Number of users waiting in the reservation queue for a book."""
    return fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                           "AND BorrowState = 0 AND BookingState > 0", (book_id,))["c"]


def count_user_loans(conn, student_id):
    """Number of books a user currently has on loan."""
    return fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                     (student_id,))["c"]


def reindex_queue(conn, book_id):
    """Renumber reservation queue positions of a book as 1..n in first-come order."""
    rows = fetch_all(conn,
                     "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                     "AND BookingState > 0 ORDER BY BookingState, BorrowTime, StudentId", (book_id,))
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                     (position, row["StudentId"], book_id))


def refresh_inventory(conn, book_id):
    """Recalculate NumCanBorrow (available copies) and NumBookinged (reservations) for a book.

    Must be called inside a transaction, using the transaction's connection.
    """
    book = fetch_one(conn, "SELECT NumStorage FROM book WHERE BookId = ?", (book_id,))
    if book is None:
        return
    reindex_queue(conn, book_id)
    storage = int(book["NumStorage"] or 0)
    loans = count_active_loans(conn, book_id)
    queued = count_reservations(conn, book_id)
    available = max(0, storage - loans)
    conn.execute("UPDATE book SET NumCanBorrow = ?, NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP "
                 "WHERE BookId = ?", (available, queued, book_id))
