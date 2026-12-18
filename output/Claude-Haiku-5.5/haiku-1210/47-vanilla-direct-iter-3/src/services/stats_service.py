"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    @staticmethod
    def _scalar(sql):
        rows = db_manager.execute_query(sql)
        return rows[0]["c"] if rows else 0

    def get_overview(self):
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            }
        except DatabaseError:
            return None

    def get_low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return None

    def get_circulation_frequency(self):
        """Books sorted by how many circulation records they have (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Times "
                "FROM book b LEFT JOIN user_book ub ON b.BookId = ub.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return None

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS c "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY c DESC"
            )
        except DatabaseError:
            return None

    def generate_charts(self):
        """Create a bar chart (circulation frequency) and a pie chart (categories). Returns paths."""
        paths = []
        frequency = self.get_circulation_frequency() or []
        bar_data = {row["BookId"]: row["Times"] for row in frequency[:10]}
        bar_path = chart_generator.generate_bar_chart(
            bar_data, "Top 10 Books by Circulation Frequency", "circulation_frequency")
        if bar_path:
            paths.append(bar_path)
        categories = self.get_category_distribution() or []
        pie_data = {row["Category"]: row["c"] for row in categories}
        pie_path = chart_generator.generate_pie_chart(
            pie_data, "Book Distribution by Category", "category_distribution")
        if pie_path:
            paths.append(pie_path)
        return paths


stats_service = StatsService()
