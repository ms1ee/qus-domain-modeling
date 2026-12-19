"""Loan and reservation-queue helpers. All functions run inside an open transaction connection."""
from datetime import date

from utils.database import fetch_one


def count_active_loans(conn, student_id):
    row = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,))
    return row["cnt"] if row else 0


def queue_head(conn, book_id):
    row = fetch_one(conn, "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1", (book_id,))
    return row["StudentId"] if row else None


def add_to_queue(conn, student_id, book_id):
    """Append a user to the reservation queue. Returns the queue position."""
    book = fetch_one(conn, "SELECT NumBookinged FROM book WHERE BookId = ?", (book_id,))
    position = book["NumBookinged"] + 1
    conn.execute("UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                 (position, book_id))
    today = date.today().isoformat()
    existing = fetch_one(conn, "SELECT StudentId FROM user_book WHERE StudentId = ? AND BookId = ?",
                         (student_id, book_id))
    if existing:
        conn.execute(
            "UPDATE user_book SET BorrowTime = ?, BorrowState = 0, BookingState = ?, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
            (today, position, student_id, book_id),
        )
    else:
        conn.execute(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 0, ?)",
            (student_id, book_id, today, position),
        )
    return position


def remove_from_queue(conn, student_id, book_id):
    """Remove a user from the reservation queue and shift later positions up.
    Returns the removed position, or 0 if the user was not queued."""
    record = fetch_one(conn, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                       (student_id, book_id))
    if not record or record["BookingState"] <= 0:
        return 0
    position = record["BookingState"]
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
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
    return position
