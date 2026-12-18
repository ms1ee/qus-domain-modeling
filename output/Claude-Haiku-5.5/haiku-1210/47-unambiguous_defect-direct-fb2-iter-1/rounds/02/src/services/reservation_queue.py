"""Reservation queue helpers that run inside an open database transaction."""


def remove_reservation_in_tx(tx, student_id, book_id):
    """Remove a student's reservation and shift the queue positions behind it.

    A never-borrowed reservation row is deleted; a row with history is kept
    with BookingState reset to 0. Returns True if a reservation was removed.
    """
    row = tx.query_one(
        "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    if row is None or int(row["BookingState"] or 0) <= 0:
        return False
    position = int(row["BookingState"])
    tx.execute(
        "UPDATE user_book SET BookingState = BookingState - 1 "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    tx.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )
    if row["ReturnTime"] is None and int(row["BorrowState"] or 0) == 0:
        tx.execute(
            "DELETE FROM user_book WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        )
    else:
        tx.execute(
            "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        )
    return True


def pop_first_reservation(tx, book_id):
    """Dequeue the first reserver of a book. Returns that reservation row, or None."""
    row = tx.query_one(
        "SELECT * FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState ASC LIMIT 1",
        (book_id,),
    )
    if row is None:
        return None
    remove_reservation_in_tx(tx, row["StudentId"], book_id)
    return row
