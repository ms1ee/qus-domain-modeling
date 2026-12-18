"""System-wide statistics used by the administrator menus."""

from config.settings import BUSINESS_RULES
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        value = list(rows[0].values())[0]
        return value or 0

    def circulation_frequency(self, limit=None):
        sql = """
            SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.RecordId) AS times
            FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId
            GROUP BY b.BookId, b.BookName
            ORDER BY times DESC, b.BookId
        """
        if limit:
            return db_manager.execute_query(sql + " LIMIT ?", (int(limit),))
        return db_manager.execute_query(sql)

    def get_overview(self):
        threshold = int(BUSINESS_RULES["low_stock_threshold"])
        return {
            "total_books": self._scalar("SELECT COUNT(*) FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
            "low_stock": db_manager.execute_query(
                "SELECT BookId, BookName, NumCanBorrow FROM book WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookId",
                (threshold,),
            ),
            "frequency": self.circulation_frequency(),
            "threshold": threshold,
        }

    def generate_charts(self):
        """Create PNG charts in data/charts. Returns the list of file paths."""
        return chart_generator.generate_all()


stats_service = StatsService()
