"""System statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import count_of, db_manager


class StatsService:
    """Read-only statistics derived from database queries."""

    def get_overview(self):
        return {
            "total_books": count_of("SELECT COUNT(*) AS c FROM book"),
            "total_users": count_of("SELECT COUNT(*) AS c FROM user"),
            "active_loans": count_of("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": count_of(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Total "
            "FROM book GROUP BY 1 ORDER BY Total DESC"
        )

    def generate_charts(self):
        """Generate PNG charts into data/charts. Returns the list of created file paths."""
        chart_generator.clear_old_charts()
        paths = []

        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["BookName"][:15] for row in frequency],
                [row["Frequency"] for row in frequency],
                "Top 10 Most Circulated Books",
                "circulation_frequency.png",
            )
            if path:
                paths.append(path)

        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["Category"] for row in categories],
                [row["Total"] for row in categories],
                "Book Distribution by Category",
                "category_distribution.png",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
