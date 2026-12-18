"""System statistics service: totals, low stock, circulation ranking and chart data."""
from datetime import datetime

from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Read-only statistics computed from the database."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(rows[0]["c"] or 0)

    def get_summary(self) -> dict:
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD) -> list:
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self) -> list:
        """Books sorted by how many times they have been borrowed (most circulated first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.BookId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )

    def generate_charts(self) -> list:
        """Generate bar and pie charts into data/charts. Returns the saved PNG paths."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        paths = []

        ranking = [row for row in self.get_circulation_frequency() if row["Times"]][:10]
        if ranking:
            path = chart_generator.create_bar_chart(
                [(row["BookName"] or "")[:18] for row in ranking],
                [row["Times"] for row in ranking],
                "Top 10 Most Circulated Books",
                f"circulation_frequency_{stamp}.png",
                xlabel="Book",
                ylabel="Times borrowed",
            )
            if path:
                paths.append(path)

        stock_rows = db_manager.execute_query(
            "SELECT BookName, NumStorage FROM book ORDER BY NumStorage ASC, BookName LIMIT 10"
        )
        if stock_rows:
            path = chart_generator.create_bar_chart(
                [(row["BookName"] or "")[:18] for row in stock_rows],
                [row["NumStorage"] for row in stock_rows],
                "Stock Levels (Lowest 10 Books)",
                f"stock_levels_{stamp}.png",
                xlabel="Book",
                ylabel="Stock quantity",
            )
            if path:
                paths.append(path)

        summary = self.get_summary()
        path = chart_generator.create_pie_chart(
            ["Available", "On loan"],
            [summary["available_copies"], summary["active_loans"]],
            "Copy Availability",
            f"availability_pie_{stamp}.png",
        )
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
