"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    """Aggregates figures for the administrator's statistics screen and charts."""

    def get_summary(self) -> dict:
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": borrow_service.count_active_loans(),
            "reservations": borrow_service.count_reservations(),
        }

    def get_insufficient_stock(self, threshold: int = LOW_STOCK_THRESHOLD) -> list:
        return [
            {"BookId": book.book_id, "BookName": book.book_name, "NumStorage": book.num_storage}
            for book in book_service.get_insufficient_stock(threshold)
        ]

    def get_circulation_frequency(self) -> list:
        return borrow_service.get_circulation_frequency()

    def get_category_distribution(self) -> list:
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Total FROM book "
            "GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Total DESC"
        )

    def generate_charts(self) -> list:
        """Create the statistical charts and return the PNG paths that were saved."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["Times"] > 0][:10]
        if frequency:
            paths.append(chart_generator.bar_chart(
                [row["BookName"] for row in frequency],
                [row["Times"] for row in frequency],
                "Top 10 Most Circulated Books",
                "circulation_bar",
            ))
        categories = self.get_category_distribution()
        if categories:
            paths.append(chart_generator.pie_chart(
                [row["Category"] for row in categories],
                [row["Total"] for row in categories],
                "Book Distribution by Category",
                "category_pie",
            ))
        low_stock = self.get_insufficient_stock()
        if low_stock:
            paths.append(chart_generator.bar_chart(
                [row["BookName"] for row in low_stock],
                [row["NumStorage"] for row in low_stock],
                f"Books with Stock Below {LOW_STOCK_THRESHOLD}",
                "low_stock_bar",
            ))
        return [path for path in paths if path]


statistics_service = StatisticsService()
