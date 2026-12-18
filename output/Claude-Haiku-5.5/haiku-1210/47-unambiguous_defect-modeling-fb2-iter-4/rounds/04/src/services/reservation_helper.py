"""Shared reservation-queue maintenance used by several services."""
from utils.database import fetch_rows


def remove_reservation(conn, student_id, book_id):
    """Clear a pending reservation, renumber the queue and decrement the reservation count.

    Must run inside an open transaction. Returns True if a reservation was removed.
    """
    rows = fetch_rows(
        conn,
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
        "AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    if not rows:
        return False
    position = rows[0]["BookingState"]
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1 "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
        (book_id,),
    )
    return True
