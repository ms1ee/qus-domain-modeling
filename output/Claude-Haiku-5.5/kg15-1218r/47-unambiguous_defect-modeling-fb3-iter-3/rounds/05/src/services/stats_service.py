"""System-wide statistics and chart data preparation."""

from collections import Counter

from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    @staticmethod
    def _scalar(sql: str):
        rows = db_manager.execute_query(sql)
        if not rows:
            return 0
        return list(rows[0].values())[0] or 0

    def get_summary(self):
        try:
            summary = {
                "total_books": self._scalar("SELECT COUNT(*) FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
            }
        except DatabaseError:
            return None
        summary["low_stock"] = book_service.get_low_stock_books()
        return summary

    def get_circulation_frequency(self, limit=None):
        """Books sorted by circulation frequency (borrow records, descending)."""
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )
        try:
            rows = db_manager.execute_query(sql)
        except DatabaseError:
            return None
        return rows[:limit] if limit else rows

    def get_category_distribution(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT Category FROM book")
        except DatabaseError:
            return []
        counter = Counter((row["Category"] or "Uncategorized") for row in rows)
        return counter.most_common()

    def generate_charts(self) -> list:
        """Generate bar and pie charts from database results; returns saved PNG paths."""
        chart_generator.cleanup_old_charts()
        paths = []
        frequency = self.get_circulation_frequency(limit=10) or []
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["BookName"][:18] for row in frequency],
                [row["Frequency"] for row in frequency],
                "Top Circulated Books",
                prefix="circulation_frequency",
                x_label="Book",
                y_label="Times circulated",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [name for name, _ in categories],
                [count for _, count in categories],
                "Book Distribution by Category",
                prefix="category_distribution",
            )
            if path:
                paths.append(path)
        summary = self.get_summary()
        if summary and summary["total_copies"] > 0:
            on_loan = summary["total_copies"] - summary["available_copies"]
            path = chart_generator.generate_pie_chart(
                ["On loan", "Available"],
                [on_loan, summary["available_copies"]],
                "Copy Circulation Status",
                prefix="loan_status",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
