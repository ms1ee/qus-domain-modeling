"""Helpers for loan counts and the per-book reservation queue. All functions run inside a transaction cursor."""


def get_reservation(cursor, student_id, book_id):
    """Return the user_book row for a student and book as a dict, or None."""
    cursor.execute(
        "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    row = cursor.fetchone()
    return dict(row) if row else None


def count_active_loans(cursor, book_id):
    cursor.execute("SELECT COUNT(*) AS n FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,))
    return int(cursor.fetchone()["n"] or 0)


def count_user_loans(cursor, student_id):
    cursor.execute("SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,))
    return int(cursor.fetchone()["n"] or 0)


def next_in_queue(cursor, book_id):
    """Return the first user in the reservation queue for a book as a dict, or None."""
    cursor.execute(
        "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState LIMIT 1",
        (book_id,),
    )
    row = cursor.fetchone()
    return dict(row) if row else None


def cancel_reservation(cursor, student_id, book_id):
    """Remove a user from the reservation queue and close the gap in queue positions.

    Returns True if a reservation was removed.
    """
    rec = get_reservation(cursor, student_id, book_id)
    if not rec or int(rec["BookingState"] or 0) <= 0:
        return False
    position = int(rec["BookingState"])
    cursor.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    cursor.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    cursor.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )
    return True
