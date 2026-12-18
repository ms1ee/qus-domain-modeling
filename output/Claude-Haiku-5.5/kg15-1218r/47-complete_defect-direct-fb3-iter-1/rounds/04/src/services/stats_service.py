"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from models.records import Record
from utils.chart_generator import chart_generator
from utils.database import db_manager
from datetime import datetime


class StatsService:
    """Queries aggregate data for the administrator statistics menu."""

    def _scalar(self, sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_overview(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book"),
            "active_loans": self._scalar(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose current (available) stock is below the threshold."""
        rows = db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow AS CurrentStock FROM book "
            "WHERE NumCanBorrow < ? ORDER BY CurrentStock, BookName", (threshold,))
        return [Record(r) for r in rows]

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed or returned."""
        rows = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.id) AS Circulation FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Circulation DESC, b.BookName ASC")
        return [Record(r) for r in rows]

    def generate_charts(self):
        """Create the circulation bar chart and copy availability pie chart. Returns paths."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.create_bar_chart(
                [r.BookName for r in frequency],
                [int(r.Circulation) for r in frequency],
                "Top circulated books", f"circulation_bar_{stamp}",
                "Book", "Times circulated")
            if path:
                paths.append(path)
        overview = self.get_overview()
        total = overview["total_copies"]
        available = overview["available_copies"]
        if total > 0:
            on_loan = max(total - available, 0)
            path = chart_generator.create_pie_chart(
                ["Available", "On loan"], [available, on_loan],
                "Copy availability", f"availability_pie_{stamp}")
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
