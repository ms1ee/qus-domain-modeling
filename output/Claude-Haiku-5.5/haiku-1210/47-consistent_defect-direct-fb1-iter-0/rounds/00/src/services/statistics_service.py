"""System-wide statistics and chart generation."""

from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    """Aggregates circulation and inventory statistics."""

    def get_overview(self):
        rows = db_manager.execute_query(
            "SELECT (SELECT COUNT(*) FROM book) AS total_books, "
            "(SELECT COUNT(*) FROM user) AS total_users, "
            "(SELECT COUNT(*) FROM user_book WHERE BorrowState = 1) AS active_loans, "
            "(SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0) AS reservations, "
            "(SELECT COALESCE(SUM(NumStorage), 0) FROM book) AS total_copies, "
            "(SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book) AS available_copies")
        return rows[0] if rows else {}

    def get_low_stock_books(self):
        return book_service.get_low_stock_books()

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how many times they have been borrowed (descending)."""
        sql = ("SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS Frequency FROM book b "
               "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
               "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC")
        if limit is not None:
            return db_manager.execute_query(sql + " LIMIT ?", (int(limit),))
        return db_manager.execute_query(sql)

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Count "
            "FROM book GROUP BY 1 ORDER BY Count DESC")

    def generate_charts(self):
        """Create the circulation bar chart and category pie chart. Returns saved PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency(limit=10)
        if frequency:
            bar = chart_generator.bar_chart(
                [str(row["BookName"])[:15] for row in frequency],
                [row["Frequency"] for row in frequency],
                "Top 10 Books by Circulation Frequency",
                prefix="circulation_frequency",
                x_label="Book",
                y_label="Times borrowed",
            )
            if bar:
                paths.append(bar)
        distribution = self.get_category_distribution()
        if distribution:
            pie = chart_generator.pie_chart(
                [row["Category"] for row in distribution],
                [row["Count"] for row in distribution],
                "Book Distribution by Category",
                prefix="category_distribution",
            )
            if pie:
                paths.append(pie)
        return paths


statistics_service = StatisticsService()
