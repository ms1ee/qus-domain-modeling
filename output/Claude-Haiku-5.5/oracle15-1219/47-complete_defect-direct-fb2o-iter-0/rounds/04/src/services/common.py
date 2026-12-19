"""Shared helpers for the service layer."""
from utils.database import db_manager  # noqa: F401  (kept for type consistency)


class BusinessError(Exception):
    """Raised inside a transaction to roll back and report a business rule violation."""


def clean(value):
    """Convert an input value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


def current_operator():
    """Return the student ID of the logged-in user, or 'system'."""
    from services.auth_service import auth_service  # imported lazily to avoid cycles
    user = auth_service.current_user
    return user.student_id if user is not None else "system"


def remove_from_queue(tx, record_id, book_id):
    """Delete a reservation record, renumber the rest of the queue and update the reservation count."""
    row = tx.one("SELECT BookingState FROM user_book WHERE RecordId = ?", (record_id,))
    if row is None:
        return
    position = row["BookingState"]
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
