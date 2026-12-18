"""Shared loan and reservation bookkeeping helpers. Functions run inside a transaction connection."""


def active_loan_count(conn, student_id):
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
    ).fetchone()
    return int(row["cnt"] or 0)


def active_loans_for_book(conn, book_id):
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
    ).fetchone()
    return int(row["cnt"] or 0)


def has_active_loan(conn, student_id, book_id):
    row = conn.execute(
        "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (student_id, book_id)
    ).fetchone()
    return row is not None


def queue_entry(conn, student_id, book_id):
    """Return the user's reservation row for the book, or None."""
    return conn.execute(
        "SELECT StudentId, BookingState FROM user_book "
        "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    ).fetchone()


def first_in_queue(conn, book_id):
    """Return the head of the reservation queue for a book, or None."""
    return conn.execute(
        "SELECT StudentId, BookingState FROM user_book "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState, rowid LIMIT 1",
        (book_id,),
    ).fetchone()


def renumber_queue(conn, book_id):
    """Re-number queue positions 1..n (first come, first served) and refresh NumBookinged."""
    rows = conn.execute(
        "SELECT rowid AS rid FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY BookingState, rowid",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE rowid = ?", (position, row["rid"]))
    conn.execute("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), book_id))


def remove_reservation(conn, student_id, book_id):
    """Delete the user's reservation for a book and renumber the queue. Returns True if removed."""
    cursor = conn.execute(
        "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    if cursor.rowcount and cursor.rowcount > 0:
        renumber_queue(conn, book_id)
        return True
    return False
