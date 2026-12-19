"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    def get_summary(self):
        """Return a dictionary of statistics, or None if the database is unavailable."""
        try:
            def scalar(sql):
                return int(db_manager.execute_query(sql)[0]["c"])

            summary = {
                "total_books": scalar("SELECT COUNT(*) AS c FROM book"),
                "total_users": scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "active_reservations": scalar(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
                ),
                "low_stock": db_manager.execute_query(
                    "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                    "ORDER BY NumStorage, BookName",
                    (LOW_STOCK_THRESHOLD,),
                ),
                "circulation": db_manager.execute_query(
                    "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS times FROM book b "
                    "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                    "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
                ),
                "categories": db_manager.execute_query(
                    "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
                    "COUNT(*) AS c FROM book GROUP BY category ORDER BY c DESC"
                ),
            }
        except DatabaseError:
            return None
        return summary

    def generate_charts(self, summary=None) -> list:
        """Generate PNG charts (circulation bar, category pie, low-stock bar). Returns saved paths."""
        summary = summary or self.get_summary()
        if summary is None:
            return []
        circulation = [(row["BookName"], row["times"]) for row in summary["circulation"] if row["times"]][:15]
        categories = [(row["category"], row["c"]) for row in summary["categories"]]
        low_stock = [(row["BookName"], row["NumStorage"]) for row in summary["low_stock"]]
        paths = []
        for path in (
            chart_generator.bar_chart_circulation(circulation),
            chart_generator.pie_chart_category(categories),
            chart_generator.bar_chart_low_stock(low_stock),
        ):
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
