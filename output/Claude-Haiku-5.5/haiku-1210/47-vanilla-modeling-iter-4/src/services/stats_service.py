"""System statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_error


class StatsService:
    """Read-only statistics computed from database queries."""

    def get_summary(self):
        """Return a dict with totals, or None on error."""
        try:
            books = db_manager.execute_query(
                "SELECT COUNT(*) AS titles, COALESCE(SUM(NumStorage), 0) AS copies FROM book"
            )[0]
            users = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")[0]["total"]
            loans = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"
            )[0]["total"]
            reservations = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            )[0]["total"]
        except Exception as exc:
            log_error("stats_summary", str(exc))
            return None
        return {
            "total_books": books["titles"],
            "total_copies": books["copies"],
            "total_users": users,
            "active_loans": loans,
            "reservations": reservations,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD) -> list:
        """Books whose stock quantity is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except Exception as exc:
            log_error("low_stock", str(exc))
            return []

    def get_circulation_frequency(self) -> list:
        """Books sorted by circulation frequency (number of loan records), descending."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(u.BookId) AS Frequency FROM book b "
                "LEFT JOIN user_book u ON u.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
            )
        except Exception as exc:
            log_error("circulation_frequency", str(exc))
            return []

    def get_category_distribution(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Total "
                "FROM book GROUP BY Category ORDER BY Total DESC"
            )
        except Exception as exc:
            log_error("category_distribution", str(exc))
            return []

    def generate_charts(self) -> list:
        """Create the statistical charts (PNG files in data/charts). Returns saved paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in frequency],
                [row["Frequency"] for row in frequency],
                "Top 10 Books by Circulation Frequency",
                "circulation_frequency",
                ylabel="Loan records",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.pie_chart(
                [row["Category"] for row in categories],
                [row["Total"] for row in categories],
                "Book Distribution by Category",
                "category_distribution",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
