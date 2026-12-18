"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatisticsService:
    """Aggregates data from the database for the statistics menu and charts."""

    def _scalar(self, sql):
        try:
            return db_manager.execute_query(sql)[0]["value"] or 0
        except (DatabaseError, IndexError, KeyError):
            return 0

    def _rows(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_summary(self):
        total_stock = self._scalar("SELECT SUM(NumStorage) AS value FROM book")
        available = self._scalar("SELECT SUM(NumCanBorrow) AS value FROM book")
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS value FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS value FROM user"),
            "total_stock": total_stock,
            "available_copies": available,
            "active_loans": self._scalar("SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS value FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return self._rows(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    def get_circulation_frequency(self):
        return self._rows(
            "SELECT b.BookName, b.BookId, COUNT(ub.RecordId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName")

    def get_category_distribution(self):
        return self._rows(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Count FROM book "
            "GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Count DESC")

    def generate_charts(self):
        """Create bar and pie charts as PNG files in data/charts. Returns the saved paths."""
        paths = []
        chart_generator.cleanup_old_charts()

        frequency = [row for row in self.get_circulation_frequency() if row["Frequency"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in frequency],
                [row["Frequency"] for row in frequency],
                "Top Circulated Books", "circulation_frequency", "Book", "Number of loans")
            if path:
                paths.append(path)

        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.pie_chart(
                [row["Category"] for row in categories],
                [row["Count"] for row in categories],
                "Books by Category", "category_distribution")
            if path:
                paths.append(path)

        summary = self.get_summary()
        available = summary["available_copies"]
        on_loan = max(summary["total_stock"] - available, 0)
        path = chart_generator.pie_chart(
            ["Available", "On loan"], [available, on_loan],
            "Copies: Available vs. On Loan", "loan_status")
        if path:
            paths.append(path)
        return paths


statistics_service = StatisticsService()
