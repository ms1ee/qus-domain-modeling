"""Reservation queue helpers. Every function expects to run inside an open transaction."""


def next_queue_position(conn, book_id):
    """Return the queue number a new reservation for the book would receive."""
    row = conn.execute(
        "SELECT COALESCE(MAX(BookingState), 0) + 1 AS pos FROM user_book "
        "WHERE BookId = ? AND BookingState > 0",
        (book_id,),
    ).fetchone()
    return int(row["pos"])


def release_reservation(conn, student_id, book_id):
    """Remove a student's reservation, shift later queue entries forward and fix the counter."""
    row = conn.execute(
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
        (student_id, book_id),
    ).fetchone()
    if row is None:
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
