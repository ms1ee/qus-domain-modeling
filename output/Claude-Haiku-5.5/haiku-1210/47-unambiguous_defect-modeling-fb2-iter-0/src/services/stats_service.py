"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregated figures for administrators."""

    def _scalar(self, sql: str) -> int:
        try:
            return int(db_manager.execute_query(sql)[0]["total"])
        except DatabaseError:
            return 0

    def get_totals(self) -> dict:
        return {
            "Total books": self._scalar("SELECT COUNT(*) AS total FROM book"),
            "Total users": self._scalar("SELECT COUNT(*) AS total FROM user"),
            "Current loans": self._scalar("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
            "Current reservations": self._scalar(
                "SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0"),
            "Copies available": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS total FROM book"),
        }

    def get_low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list:
        """Books whose current stock is below the threshold."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookId, BookName, NumCanBorrow AS CurrentStock FROM book "
                "WHERE NumCanBorrow < ? ORDER BY NumCanBorrow ASC, BookName ASC",
                (int(threshold),),
            )
        except DatabaseError:
            return []
        return rows

    def get_circulation_frequency(self) -> list:
        """All books with their circulation counts, sorted by frequency (descending)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.StudentId) AS Frequency "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
                "COUNT(*) AS Count FROM book "
                "GROUP BY COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') ORDER BY Count DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self) -> list:
        """Create the circulation bar chart and category pie chart as PNG files."""
        frequency = self.get_circulation_frequency()[:10]
        categories = self.get_category_distribution()
        return chart_generator.generate_circulation_charts(frequency, categories)


stats_service = StatsService()
