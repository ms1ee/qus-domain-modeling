"""Shared inventory helpers used by several services."""


def renumber_reservation_queue(conn, book_id):
    """Renumber the reservation queue of a book as 1..n and refresh NumBookinged."""
    rows = conn.execute(
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState, BorrowTime, StudentId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
            (position, row["StudentId"], book_id),
        )
    conn.execute(
        "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (len(rows), book_id),
    )
