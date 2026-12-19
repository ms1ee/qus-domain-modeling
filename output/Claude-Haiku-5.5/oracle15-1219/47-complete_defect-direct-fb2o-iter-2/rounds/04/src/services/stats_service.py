"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows or rows[0]["c"] is None:
            return 0
        return rows[0]["c"]

    def get_overview(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 "
                "AND ReturnTime IS NULL AND BookingState > 0"
            ),
        }

    def get_low_stock_books(self):
        """Books whose stock quantity is below the low-stock threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.id) AS TimesBorrowed FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY TimesBorrowed DESC, b.BookName"
        )

    def generate_charts(self):
        """Create a bar chart and a pie chart in data/charts. Returns the saved paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        bar_path = chart_generator.bar_chart(
            "Top 10 Most Circulated Books",
            [str(row["BookName"])[:20] for row in frequency],
            [int(row["TimesBorrowed"]) for row in frequency],
            name="circulation_frequency",
            xlabel="Book",
            ylabel="Times borrowed",
        )
        if bar_path:
            paths.append(bar_path)
        overview = self.get_overview()
        pie_path = chart_generator.pie_chart(
            "Copies: Available vs On Loan",
            ["Available", "On loan"],
            [overview["available_copies"], overview["active_loans"]],
            name="copy_status",
        )
        if pie_path:
            paths.append(pie_path)
        return paths


stats_service = StatsService()
