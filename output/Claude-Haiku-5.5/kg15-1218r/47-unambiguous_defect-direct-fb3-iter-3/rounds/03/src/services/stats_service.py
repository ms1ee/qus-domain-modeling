"""System-wide statistics and chart generation."""
from datetime import datetime

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager, DatabaseError


class StatsService:
    """Read-only statistics derived from the database."""

    @staticmethod
    def _count(sql, params=()):
        return int(db_manager.execute_query(sql, params)[0]["cnt"])

    def get_summary(self):
        try:
            return {
                "total_books": self._count("SELECT COUNT(*) AS cnt FROM book"),
                "total_users": self._count("SELECT COUNT(*) AS cnt FROM user"),
                "active_loans": self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"),
            }
        except DatabaseError:
            return {}

    def get_low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BorrowTime IS NOT NULL "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Count "
                "FROM book GROUP BY 1 ORDER BY 2 DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create a bar chart (circulation frequency) and a pie chart (categories). Returns saved paths."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        bar_path = chart_generator.bar_chart(
            [row["BookName"] for row in frequency],
            [row["Times"] for row in frequency],
            "Top 10 Books by Circulation Frequency",
            f"circulation_frequency_{stamp}.png",
            xlabel="Book title",
            ylabel="Times borrowed",
        )
        if bar_path:
            paths.append(bar_path)
        categories = self.get_category_distribution()
        pie_path = chart_generator.pie_chart(
            [row["Category"] for row in categories],
            [row["Count"] for row in categories],
            "Book Distribution by Category",
            f"category_distribution_{stamp}.png",
        )
        if pie_path:
            paths.append(pie_path)
        return paths


stats_service = StatsService()
