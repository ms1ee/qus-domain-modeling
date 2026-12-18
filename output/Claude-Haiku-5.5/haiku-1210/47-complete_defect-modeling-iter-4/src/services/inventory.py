"""Inventory maintenance helpers shared by the services."""
from utils.database import db_manager


def refresh_inventory(book_id, conn=None):
    """Recompute the available and reserved quantities of a book from its source data."""
    sql = """
        UPDATE book SET
            NumCanBorrow = NumStorage,
            NumBookinged = (SELECT COUNT(*) FROM user_book ub
                            WHERE ub.BookId = book.BookId AND ub.BookingState > 0)
        WHERE BookId = ?
    """
    if conn is None:
        return db_manager.execute_update(sql, (book_id,))
    return conn.execute(sql, (book_id,)).rowcount


def renumber_queue(conn, book_id):
    """Re-assign consecutive reservation queue numbers (1..n) for a book."""
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState, RecordId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                     (position, row["RecordId"]))
