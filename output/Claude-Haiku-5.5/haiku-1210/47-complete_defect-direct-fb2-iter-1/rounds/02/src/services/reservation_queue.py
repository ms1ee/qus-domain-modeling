"""Helpers that keep the reservation queue numbers and counters consistent."""


def remove_reservation_row(conn, record_id):
    """Delete a waiting reservation, renumber the queue and decrement the book's reservation count.

    Must be called inside an open transaction with the given connection.
    Returns True when a reservation was removed.
    """
    row = conn.execute(
        "SELECT BookId, BookingState FROM user_book "
        "WHERE RecordId = ? AND BorrowState = 0 AND BookingState > 0",
        (record_id,),
    ).fetchone()
    if row is None:
        return False
    book_id, position = row
    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (record_id,))
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1 "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )
    return True


def remove_all_reservations_for_user(conn, student_id):
    """Remove every waiting reservation of a user (used when the user is deleted)."""
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY RecordId",
        (student_id,),
    ).fetchall()
    for (record_id,) in rows:
        remove_reservation_row(conn, record_id)
    return len(rows)
