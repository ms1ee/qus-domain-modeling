"""Helpers shared by several services."""


def remove_reservation(tx, record: dict) -> None:
    """Delete a reservation row, shift later queue positions forward and decrement the reservation count.

    record must contain RecordId, BookId and BookingState.
    """
    tx.update("DELETE FROM user_book WHERE RecordId = ?", (record["RecordId"],))
    tx.update(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ? AND BorrowState = 0",
        (record["BookId"], record["BookingState"]),
    )
    tx.update(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (record["BookId"],),
    )
