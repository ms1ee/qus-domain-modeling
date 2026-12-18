"""System statistics and chart data generation."""
from config.settings import BUSINESS_RULES
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregates database results for the administrator dashboard and charts."""

    @staticmethod
    def _count(sql, params=()) -> int:
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return 0
        return int(rows[0]["total"] or 0) if rows else 0

    def get_summary(self) -> dict:
        days = BUSINESS_RULES["loan_period_days"]
        return {
            "total_books": self._count("SELECT COUNT(*) AS total FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS total FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count("SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0"),
            "overdue_loans": self._count(
                "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1 AND BorrowTime < date('now', ?)",
                (f"-{days} days",),
            ),
        }

    def get_low_stock_books(self) -> list[dict]:
        threshold = BUSINESS_RULES["low_stock_threshold"]
        try:
            return db_manager.execute_query(
                "SELECT BookId AS book_id, BookName AS book_name, NumStorage AS stock FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self) -> list[dict]:
        """Books sorted by how often they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId AS book_id, b.BookName AS book_name, COUNT(ur.RecordId) AS times "
                "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId AND ur.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self) -> list[dict]:
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
                "COUNT(*) AS total FROM book GROUP BY category ORDER BY total DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self) -> list[str]:
        """Create a circulation bar chart and a category pie chart. Returns saved PNG paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["times"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["book_name"][:20] for row in frequency],
                [row["times"] for row in frequency],
                "Top 10 Most Circulated Books",
                "Book",
                "Times borrowed",
                prefix="circulation_bar",
            )
            if path:
                paths.append(path)
        distribution = self.get_category_distribution()
        if distribution:
            path = chart_generator.pie_chart(
                [row["category"] for row in distribution],
                [row["total"] for row in distribution],
                "Book Distribution by Category",
                prefix="category_pie",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
