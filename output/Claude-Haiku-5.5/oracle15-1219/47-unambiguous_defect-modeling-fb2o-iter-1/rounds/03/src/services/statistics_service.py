"""System-wide statistics and chart data preparation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    return rows[0]["c"] if rows else 0


class StatisticsService:
    def get_summary(self):
        return {
            "total_books": _scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0 AND BorrowState = 0"
            ),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how many times they were borrowed (most first)."""
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.BookId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        return db_manager.execute_query(sql, params)

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT CASE WHEN Category IS NULL OR Category = '' THEN 'Uncategorized' "
            "ELSE Category END AS category, COUNT(*) AS cnt FROM book "
            "GROUP BY 1 ORDER BY cnt DESC"
        )

    def create_statistics_charts(self):
        """Generate PNG charts from database results. Returns the saved file paths."""
        paths = []
        frequency = self.get_circulation_frequency(limit=10)
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["BookName"][:18] for row in frequency],
                [row["times"] for row in frequency],
                "Top 10 Most Circulated Books",
                "circulation_bar",
                xlabel="Book title",
                ylabel="Times circulated",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["category"] for row in categories],
                [row["cnt"] for row in categories],
                "Book Distribution by Category",
                "category_pie",
            )
            if path:
                paths.append(path)
        return paths


statistics_service = StatisticsService()
