"""Statistics service: system-wide summaries and chart generation."""

from typing import List, Optional

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregates library data for administrators."""

    @staticmethod
    def _scalar(sql, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self) -> dict:
        empty = {
            "total_books": 0, "total_users": 0, "total_copies": 0,
            "active_loans": 0, "reservations": 0, "low_stock": [],
        }
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
                "low_stock": db_manager.execute_query(
                    "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                    "ORDER BY NumStorage, BookName", (LOW_STOCK_THRESHOLD,)),
            }
        except DatabaseError:
            return empty

    def get_circulation_frequency(self) -> List[dict]:
        """Books sorted by how often they have been circulated (most frequent first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ur.BookId) AS Times "
                "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")
        except DatabaseError:
            return []

    def get_category_distribution(self) -> List[dict]:
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Times "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Times DESC")
        except DatabaseError:
            return []

    def generate_charts(self) -> List[str]:
        """Generate PNG charts into data/charts. Returns the paths of created files."""
        paths: List[Optional[str]] = []

        frequency = [row for row in self.get_circulation_frequency() if row["Times"] > 0][:10]
        if frequency:
            paths.append(chart_generator.bar_chart(
                [row["BookName"] for row in frequency],
                [row["Times"] for row in frequency],
                "Top circulated books", "circulation_frequency",
                xlabel="Book", ylabel="Circulation records"))

        categories = self.get_category_distribution()
        if categories:
            paths.append(chart_generator.pie_chart(
                [row["Category"] for row in categories],
                [row["Times"] for row in categories],
                "Book titles by category", "category_distribution"))

        try:
            available = self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book")
            on_loan = self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        except DatabaseError:
            available, on_loan = 0, 0
        if available + on_loan > 0:
            paths.append(chart_generator.pie_chart(
                ["On shelf", "On loan"], [available, on_loan],
                "Copies on shelf vs. on loan", "loan_status"))

        return [path for path in paths if path]


stats_service = StatsService()
