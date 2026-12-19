"""System-wide statistics and chart generation based on database queries."""

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import get_actor, log_operation


class StatisticsService:
    @staticmethod
    def _scalar(sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["n"] or 0) if rows else 0

    def get_summary(self):
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS n FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS n FROM user"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS n FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS n FROM book"),
                "active_loans": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar(
                    "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
                ),
            }
        except DatabaseError:
            return None

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            rows = db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []
        return [
            {"book_id": row["BookId"], "book_name": row["BookName"], "num_storage": row["NumStorage"]}
            for row in rows
        ]

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(r.RecordId) AS times "
                "FROM book b LEFT JOIN user_book r ON r.BookId = b.BookId AND r.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
            )
        except DatabaseError:
            return []
        return [{"book_id": r["BookId"], "book_name": r["BookName"], "times": r["times"]} for r in rows]

    def get_category_distribution(self):
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS n FROM book "
                "GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY n DESC"
            )
        except DatabaseError:
            return []
        return [{"category": r["category"], "count": r["n"]} for r in rows]

    def generate_charts(self):
        """Create bar and pie charts; returns the list of saved PNG paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["times"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["book_name"][:20] for row in frequency],
                [row["times"] for row in frequency],
                "Top circulated books",
                "circulation_frequency",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.pie_chart(
                [row["category"] for row in categories],
                [row["count"] for row in categories],
                "Book distribution by category",
                "category_distribution",
            )
            if path:
                paths.append(path)
        summary = self.get_summary()
        if summary and summary["total_copies"] > 0:
            on_loan = summary["total_copies"] - summary["available_copies"]
            path = chart_generator.pie_chart(
                ["Available", "On loan"],
                [summary["available_copies"], on_loan],
                "Copies: available vs on loan",
                "loan_status",
            )
            if path:
                paths.append(path)
        log_operation("generate_charts", get_actor(), f"charts_created={len(paths)}")
        return paths


statistics_service = StatisticsService()
