"""Helpers for maintaining the reservation queue of a book."""

# A pending reservation: not borrowed, not returned, and queued.
PENDING_SQL = "BorrowState = 0 AND ReturnTime IS NULL AND BookingState > 0"


def renumber_queue(conn, book_id):
    """Renumber pending reservations 1..N and synchronise book.NumBookinged.

    Must be called inside an open transaction with the given connection.
    """
    rows = conn.execute(
        f"SELECT RecordId FROM user_book WHERE BookId = ? AND {PENDING_SQL} "
        "ORDER BY BookingState, RecordId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                     (position, row["RecordId"]))
    conn.execute("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), book_id))
