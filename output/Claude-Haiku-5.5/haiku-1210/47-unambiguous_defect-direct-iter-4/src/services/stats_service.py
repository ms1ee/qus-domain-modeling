"""System-wide statistics and chart data."""
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.errors import DatabaseError


class StatsService:
    """Aggregates figures for administrators' statistics views."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_overview(self):
        """Return totals for books, copies, users, loans, reservations and overdue items."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
                "overdue_loans": len(borrow_service.get_overdue_loans()),
            }
        except DatabaseError:
            return {key: 0 for key in ("total_books", "total_copies", "available_copies", "total_users",
                                       "active_loans", "reservations", "overdue_loans")}

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how often they have been borrowed (most first)."""
        sql = "SELECT BookId, BookName, TotalBorrows FROM book ORDER BY TotalBorrows DESC, BookName"
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
                "COUNT(*) AS Total FROM book GROUP BY 1 ORDER BY Total DESC")
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns the saved PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency(limit=10)
        if frequency:
            path = chart_generator.bar_chart(
                [row["BookName"][:18] for row in frequency],
                [row["TotalBorrows"] for row in frequency],
                "Top 10 Most Circulated Books", "circulation_frequency",
                ylabel="Times borrowed")
            if path:
                paths.append(path)
        overview = self.get_overview()
        total = overview["total_copies"]
        available = overview["available_copies"]
        path = chart_generator.pie_chart(
            ["Available", "On loan"], [available, max(total - available, 0)],
            "Copy availability", "copy_availability")
        if path:
            paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.bar_chart(
                [row["Category"] for row in categories],
                [row["Total"] for row in categories],
                "Books per category", "category_distribution", ylabel="Number of titles")
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
