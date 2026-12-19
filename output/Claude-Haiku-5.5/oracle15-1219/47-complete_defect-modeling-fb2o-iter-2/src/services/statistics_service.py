"""System-wide statistics and chart generation."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    """Read-only statistics computed from database queries."""

    @staticmethod
    def _scalar(sql, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["total"] or 0) if rows else 0

    def get_overview(self) -> dict:
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS total FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS total FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS total FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self) -> list:
        """Books whose stock quantity is below the warning threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self) -> list:
        """Books sorted by how many times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.id) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def generate_charts(self) -> list:
        """Generate statistical charts from database results. Returns saved PNG paths."""
        paths = []
        overview = self.get_overview()
        path = chart_generator.generate_bar_chart(
            ["Books", "Copies", "Users", "Active loans", "Reservations"],
            [
                overview["total_books"],
                overview["total_copies"],
                overview["total_users"],
                overview["active_loans"],
                overview["active_reservations"],
            ],
            "Library Overview",
            "overview_bar",
            ylabel="Count",
        )
        if path:
            paths.append(path)

        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["BookName"] for row in frequency],
                [row["times"] for row in frequency],
                "Top 10 Most Circulated Books",
                "circulation_bar",
                xlabel="Book",
                ylabel="Times borrowed",
            )
            if path:
                paths.append(path)

        categories = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS total "
            "FROM book GROUP BY 1 ORDER BY total DESC"
        )
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["category"] for row in categories],
                [row["total"] for row in categories],
                "Book Distribution by Category",
                "category_pie",
            )
            if path:
                paths.append(path)
        return paths


statistics_service = StatisticsService()
