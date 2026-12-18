"""Statistics and chart generation services."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_system_event


class StatisticsService:
    """System-wide statistics computed from database query results."""

    @staticmethod
    def _count(sql):
        rows = db_manager.execute_query(sql)
        return rows[0]["total"] if rows else 0

    def get_overview(self):
        return {
            "total_books": self._count("SELECT COUNT(*) AS total FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS total FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count("SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose available stock is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow AS CurrentStock FROM book "
            "WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, "
            "COALESCE(SUM(CASE WHEN ub.BookingState = 0 THEN 1 ELSE 0 END), 0) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Count "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Count DESC"
        )

    def get_stock_status(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage), 0) - COALESCE(SUM(NumCanBorrow), 0) AS on_loan FROM book"
        )
        return rows[0] if rows else {"available": 0, "on_loan": 0}

    def generate_charts(self):
        """Create bar and pie charts in data/charts. Returns the list of PNG paths created."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            data = {row["BookId"]: row["Frequency"] for row in frequency}
            path = chart_generator.bar_chart(data, "Top 10 Books by Circulation",
                                             prefix="circulation_frequency",
                                             xlabel="Book ID", ylabel="Times circulated")
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            data = {row["Category"]: row["Count"] for row in categories}
            path = chart_generator.pie_chart(data, "Book Distribution by Category", prefix="category_distribution")
            if path:
                paths.append(path)
        stock = self.get_stock_status()
        path = chart_generator.pie_chart(
            {"Available copies": stock["available"], "Copies on loan": stock["on_loan"]},
            "Copies Available vs On Loan", prefix="stock_status")
        if path:
            paths.append(path)
        log_system_event("statistics", f"generated {len(paths)} chart(s)")
        return paths


statistics_service = StatisticsService()
