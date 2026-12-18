"""System-wide statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["cnt"] if rows else 0

    def get_low_stock_books(self):
        """Books whose stock quantity is below the threshold (default 3)."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        return borrow_service.get_circulation_frequency()

    def get_category_distribution(self):
        """{category: number of book titles} for pie charts."""
        rows = db_manager.execute_query("SELECT Category, COUNT(*) AS cnt FROM book GROUP BY Category")
        distribution = {}
        for row in rows:
            label = row["Category"] or "Uncategorized"
            distribution[label] = distribution.get(label, 0) + row["cnt"]
        return distribution

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "active_loans": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"),
            "low_stock": self.get_low_stock_books(),
            "frequency": self.get_circulation_frequency(),
        }

    def generate_charts(self):
        """Create bar and pie charts in data/charts. Returns a list of PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        bar_data = {f"{row['BookName'][:18]} ({row['BookId']})": row["Frequency"] for row in frequency}
        path = chart_generator.bar_chart(bar_data, "Top 10 Most Circulated Books",
                                         name="circulation_frequency", ylabel="Times borrowed")
        if path:
            paths.append(path)
        path = chart_generator.pie_chart(self.get_category_distribution(),
                                         "Book Distribution by Category", name="category_distribution")
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
