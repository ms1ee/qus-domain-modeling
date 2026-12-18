"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    if not rows:
        return 0
    value = list(rows[0].values())[0]
    return value or 0


class StatsService:
    """Read-only statistics used by the administrator statistics menu."""

    def get_totals(self):
        return {
            "total_books": _scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how often they have been circulated (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, "
            "COALESCE(SUM(CASE WHEN ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL "
            "THEN 1 ELSE 0 END), 0) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName "
            "ORDER BY times DESC, b.BookName"
        )

    def generate_charts(self):
        """Create bar and pie charts from database query results. Returns PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in frequency],
                [row["times"] for row in frequency],
                "Circulation Frequency (Top 10)",
                "circulation_frequency",
                xlabel="Book",
                ylabel="Circulation count",
            )
            paths.append(path)

        totals = self.get_totals()
        if totals["total_copies"] > 0:
            on_loan = totals["total_copies"] - totals["available_copies"]
            path = chart_generator.pie_chart(
                ["Available", "On loan"],
                [totals["available_copies"], on_loan],
                "Copy Availability",
                "copy_availability",
            )
            paths.append(path)

        stock_rows = db_manager.execute_query(
            "SELECT BookName, NumStorage FROM book ORDER BY NumStorage DESC, BookName LIMIT 10"
        )
        if stock_rows:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in stock_rows],
                [row["NumStorage"] for row in stock_rows],
                "Stock Quantity (Top 10)",
                "stock_levels",
                xlabel="Book",
                ylabel="Stock quantity",
            )
            paths.append(path)

        return [path for path in paths if path]


stats_service = StatsService()
