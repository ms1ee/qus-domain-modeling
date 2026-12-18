"""System statistics: totals, low-stock list, circulation frequency and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(list(rows[0].values())[0] or 0)

    def get_summary(self):
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
                "reservations": self._scalar(
                    "SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
                ),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
                "overdue": len(borrow_service.list_overdue()),
                "low_stock": len(self.get_low_stock_books()),
            }
        except DatabaseError as exc:
            log_error("STATS", str(exc))
            return None

    def get_low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by how many circulation records (loans/returns) they have."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS Frequency FROM book b "
                "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate PNG charts from database results. Returns the list of saved file paths."""
        chart_generator.clean_old_charts()
        frequency = self.get_circulation_frequency()
        summary = self.get_summary() or {}
        status = {
            "Available copies": summary.get("available_copies", 0),
            "On loan": summary.get("active_loans", 0),
        }
        return chart_generator.generate_statistics_charts(frequency, status)


stats_service = StatsService()
