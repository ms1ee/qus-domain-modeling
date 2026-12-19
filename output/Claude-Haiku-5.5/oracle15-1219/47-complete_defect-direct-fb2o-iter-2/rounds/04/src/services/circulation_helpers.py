"""Helpers shared by circulation services for maintaining the reservation queue."""


def remove_reservation(tx, student_id, book_id):
    """Remove one reservation for the student and book inside an open transaction.

    Later queue positions move forward by one and the book's reservation count drops.
    Returns True when a reservation was removed.
    """
    rows = tx.query(
        "SELECT id, BookingState FROM user_book "
        "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 "
        "AND ReturnTime IS NULL AND BookingState > 0 ORDER BY BookingState LIMIT 1",
        (student_id, book_id),
    )
    if not rows:
        return False
    row = rows[0]
    tx.update("DELETE FROM user_book WHERE id = ?", (row["id"],))
    tx.update(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BorrowState = 0 AND ReturnTime IS NULL AND BookingState > ?",
        (book_id, row["BookingState"]),
    )
    tx.update(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    return True
