"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DB_ERRORS, db_manager


class StatsService:
    """Aggregated counts used by the statistics menus."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(rows[0]["n"] or 0)

    def get_summary(self):
        """Summary counters, or None when the database is unavailable."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS n FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS n FROM user"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS n FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS n FROM book"),
                "active_loans": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0"),
                "low_stock_books": self._scalar(
                    "SELECT COUNT(*) AS n FROM book WHERE NumStorage < ?", (LOW_STOCK_THRESHOLD,)
                ),
            }
        except DB_ERRORS:
            return None

    def get_inventory_distribution(self):
        """Return (available copies, copies on loan)."""
        try:
            total = self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS n FROM book")
            available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS n FROM book")
        except DB_ERRORS:
            return 0, 0
        return available, max(total - available, 0)


stats_service = StatsService()
