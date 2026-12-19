"""System-wide statistics and chart generation."""
from datetime import datetime

from config.settings import CHART_RETENTION_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_operation


class StatsService:
    """Read-only statistics for administrators."""

    @staticmethod
    def _count(sql):
        rows = db_manager.execute_query(sql)
        return rows[0]["total"] if rows else 0

    def get_overview(self):
        total_copies = self._count("SELECT COALESCE(SUM(NumStorage), 0) AS total FROM book")
        active_loans = self._count("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1")
        return {
            "total_books": self._count("SELECT COUNT(*) AS total FROM book"),
            "total_copies": total_copies,
            "total_users": self._count("SELECT COUNT(*) AS total FROM user"),
            "active_loans": active_loans,
            "active_reservations": self._count(
                "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "available_copies": max(total_copies - active_loans, 0),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is less than the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (reservations excluded)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS Frequency FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId AND NOT (u.BorrowState = 0 AND u.BookingState > 0) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName")

    def generate_charts(self):
        """Create the circulation bar chart and loan pie chart. Returns a list of saved paths."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        overview = self.get_overview()
        bar_path = chart_generator.generate_circulation_chart(
            self.get_circulation_frequency(), f"circulation_bar_{stamp}.png")
        pie_path = chart_generator.generate_loan_pie_chart(
            overview["active_loans"], overview["available_copies"], f"loan_pie_{stamp}.png")
        chart_generator.cleanup_old_charts(CHART_RETENTION_DAYS)
        paths = [path for path in (bar_path, pie_path) if path]
        log_operation("generate_charts", auth_service.current_actor_id(), f"{len(paths)} chart(s) generated")
        return paths


stats_service = StatsService()
