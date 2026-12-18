"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    @staticmethod
    def _count(sql):
        try:
            return db_manager.execute_query(sql)[0]["c"]
        except (DatabaseError, IndexError, KeyError) as exc:
            log_error("stats", str(exc))
            return 0

    def summary(self):
        return {
            "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
            "current_loans": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage ASC, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []

    def circulation_frequency(self):
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, "
                "COUNT(CASE WHEN ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL THEN 1 END) AS Times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName ASC"
            )
        except DatabaseError:
            return []

    def category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, COUNT(*) AS Total "
                "FROM book GROUP BY 1 ORDER BY Total DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create a bar chart (top circulated books) and a pie chart (category share).
        Returns the list of saved PNG paths."""
        paths = []
        freq = self.circulation_frequency()[:10]
        bar_data = {r["BookName"]: r["Times"] for r in freq if r["Times"] > 0}
        path = chart_generator.bar_chart(bar_data, "Top Circulated Books", "circulation_bar",
                                         "Book", "Times circulated")
        if path:
            paths.append(path)
        pie_data = {r["Category"]: r["Total"] for r in self.category_distribution()}
        path = chart_generator.pie_chart(pie_data, "Book Distribution by Category", "category_pie")
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
