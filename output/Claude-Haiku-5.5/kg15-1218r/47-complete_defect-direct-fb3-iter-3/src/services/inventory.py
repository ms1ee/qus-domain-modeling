"""Inventory and reservation-queue helpers that run inside an existing transaction."""
from utils.database import db_manager


def count_active_loans(conn, book_id):
    """Return the number of copies of a book currently on loan."""
    rows = db_manager.query_on(
        conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
    )
    return int(rows[0]["cnt"])


def sync_reservation_queue(conn, book_id):
    """Renumber a book's reservation queue 1..n and sync NumBookinged. Returns the queue length."""
    rows = db_manager.query_on(
        conn,
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "AND BorrowState = 0 AND ReturnTime IS NULL ORDER BY BookingState, RecordId",
        (book_id,),
    )
    for position, row in enumerate(rows, start=1):
        db_manager.update_on(
            conn, "UPDATE user_book SET BookingState = ? WHERE RecordId = ?", (position, row["RecordId"])
        )
    db_manager.update_on(
        conn, "UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), book_id)
    )
    return len(rows)
