"""Inventory and reservation-queue helpers.

These helpers produce SQL statements that are executed inside a transaction by the
calling service, so that stock and queue changes stay consistent.
"""
from utils.database import db_manager


class InventoryService:
    def release_reservations(self, book_id, reservation_ids) -> list:
        """Statements that delete the given reservations, fix NumBookinged and renumber the queue."""
        ids = list(reservation_ids)
        statements = []
        if ids:
            placeholders = ",".join("?" * len(ids))
            statements.append((f"DELETE FROM user_book WHERE Id IN ({placeholders})", tuple(ids)))
            statements.append((
                "UPDATE book SET NumBookinged = MAX(NumBookinged - ?, 0), UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?",
                (len(ids), book_id),
            ))
            remaining = db_manager.execute_query(
                f"SELECT Id FROM user_book WHERE BookId = ? AND BookingState > 0 "
                f"AND Id NOT IN ({placeholders}) ORDER BY BookingState, Id",
                (book_id, *ids),
            )
        else:
            remaining = db_manager.execute_query(
                "SELECT Id FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState, Id",
                (book_id,),
            )
        for position, row in enumerate(remaining, start=1):
            statements.append(("UPDATE user_book SET BookingState = ? WHERE Id = ?", (position, row["Id"])))
        return statements


inventory_service = InventoryService()
