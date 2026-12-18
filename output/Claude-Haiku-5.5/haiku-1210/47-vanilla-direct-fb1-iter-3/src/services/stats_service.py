"""System statistics and chart data preparation."""
import datetime

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_operation


class StatsService:
    """Aggregated statistics computed from database queries."""

    def _scalar(self, sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold (default 3)."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))

    def get_circulation_frequency(self):
        """Books with their circulation counts, sorted from most to least circulated."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName ASC")

    def get_category_stock(self):
        """Total stock grouped by category (used for the pie chart)."""
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS CategoryName, "
            "SUM(NumStorage) AS Total FROM book GROUP BY 1 ORDER BY Total DESC")

    def generate_charts(self):
        """Generate the circulation bar chart and category pie chart. Returns saved file paths."""
        chart_generator.remove_old_charts()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        paths.append(chart_generator.bar_chart(
            [row["BookName"] for row in frequency],
            [int(row["Times"] or 0) for row in frequency],
            "Top 10 Books by Circulation Frequency",
            f"circulation_bar_{stamp}.png",
            xlabel="Book",
            ylabel="Times circulated"))
        distribution = self.get_category_stock()
        paths.append(chart_generator.pie_chart(
            [row["CategoryName"] for row in distribution],
            [int(row["Total"] or 0) for row in distribution],
            "Stock Distribution by Category",
            f"category_pie_{stamp}.png"))
        saved = [path for path in paths if path]
        log_operation("CHARTS", "system", f"generated {len(saved)} chart(s)")
        return saved


stats_service = StatsService()
