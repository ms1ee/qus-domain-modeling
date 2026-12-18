"""Inventory and reservation-queue helpers.

Every function here expects a connection that belongs to an active
transaction (see utils.database.DatabaseManager.transaction).
"""


def count_active_loans(conn, book_id):
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
        (book_id,),
    ).fetchone()
    return int(row["c"])


def count_reservations(conn, book_id):
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0",
        (book_id,),
    ).fetchone()
    return int(row["c"])


def next_queue_position(conn, book_id):
    row = conn.execute(
        "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ?",
        (book_id,),
    ).fetchone()
    return int(row["m"]) + 1


def sync_book_counters(conn, book_id):
    """Recalculate NumCanBorrow (stock minus active loans) and NumBookinged (queue size)."""
    book = conn.execute("SELECT NumStorage FROM book WHERE BookId = ?", (book_id,)).fetchone()
    if book is None:
        return
    loans = count_active_loans(conn, book_id)
    reservations = count_reservations(conn, book_id)
    available = max(int(book["NumStorage"]) - loans, 0)
    conn.execute(
        "UPDATE book SET NumCanBorrow = ?, NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (available, reservations, book_id),
    )


def renumber_queue(conn, book_id):
    """Make reservation queue positions contiguous starting at 1."""
    rows = conn.execute(
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState, CreateTime, StudentId",
        (book_id,),
    ).fetchall()
    for index, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
            (index, row["StudentId"], book_id),
        )


def cancel_reservation(conn, student_id, book_id):
    """Remove a queued reservation. Returns True when a reservation was removed."""
    row = conn.execute(
        "SELECT BookingState, BorrowState, ReturnTime FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    ).fetchone()
    if row is None or int(row["BookingState"] or 0) <= 0 or int(row["BorrowState"] or 0) == 1:
        return False
    if row["ReturnTime"] is None:
        conn.execute(
            "DELETE FROM user_book WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        )
    else:
        conn.execute(
            "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        )
    renumber_queue(conn, book_id)
    sync_book_counters(conn, book_id)
    return True
