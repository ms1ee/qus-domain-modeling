"""Helpers for maintaining the reservation queue inside an open transaction."""


def release_queue_position(conn, book_id, position):
    """Remove one reservation at `position` for a book.

    Reservations behind it move forward by one place and the book's reservation
    counter is decremented. The caller must already have changed the removed
    reservation row so that its BookingState is no longer `position`.
    """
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
