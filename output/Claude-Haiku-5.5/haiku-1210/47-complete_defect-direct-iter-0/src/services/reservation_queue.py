"""Helpers for the first-come-first-served reservation queue stored in user_book."""


def next_queue_position(tx, book_id):
    """Return the queue number for a new reservation of book_id."""
    rows = tx.query(
        "SELECT COALESCE(MAX(BookingState), 0) AS max_pos FROM user_book "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (book_id,),
    )
    return int(rows[0]["max_pos"]) + 1


def drop_reservation(tx, record_id, book_id, position):
    """Remove one queued reservation and move later queue entries forward by one place."""
    tx.update("DELETE FROM user_book WHERE RecordId = ?", (record_id,))
    tx.update(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, position),
    )
    tx.update(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
