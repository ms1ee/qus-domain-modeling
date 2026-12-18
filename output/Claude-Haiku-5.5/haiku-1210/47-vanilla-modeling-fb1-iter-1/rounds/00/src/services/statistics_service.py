"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation


class StatisticsService:
    def get_summary(self):
        """Return a dict of statistics, or None when the database is unavailable."""
        try:
            total_books = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]
            total_users = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
            loans = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"]
            reservations = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")[0]["c"]
            low_stock = db_manager.execute_query(
                "SELECT BookName AS bookName, BookId AS bookId, NumStorage AS numStorage "
                "FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookId",
                (LOW_STOCK_THRESHOLD,))
            frequency = db_manager.execute_query(
                "SELECT b.BookId AS bookId, b.BookName AS bookName, "
                "COALESCE(SUM(CASE WHEN ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL "
                "THEN 1 ELSE 0 END), 0) AS times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookId")
        except DatabaseError:
            return None
        return {
            "total_books": total_books,
            "total_users": total_users,
            "current_loans": loans,
            "current_reservations": reservations,
            "low_stock": low_stock,
            "circulation_frequency": frequency,
        }

    def generate_charts(self):
        """Generate bar and pie charts from database results. Returns list of PNG paths."""
        paths = []
        try:
            frequency = db_manager.execute_query(
                "SELECT b.BookName AS bookName, COALESCE(SUM(CASE WHEN ub.BorrowState = 1 "
                "OR ub.ReturnTime IS NOT NULL THEN 1 ELSE 0 END), 0) AS times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName LIMIT 10")
            categories = db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS cnt "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY cnt DESC")
        except DatabaseError:
            return []
        freq = [row for row in frequency if row["times"] > 0]
        if freq:
            path = chart_generator.generate_bar_chart(
                [row["bookName"] for row in freq],
                [row["times"] for row in freq],
                "Top Circulated Books", "circulation_bar")
            if path:
                paths.append(path)
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["category"] for row in categories],
                [row["cnt"] for row in categories],
                "Book Distribution by Category", "category_pie")
            if path:
                paths.append(path)
        chart_generator.clear_old_charts()
        log_operation("STATISTICS", "admin", f"Generated {len(paths)} chart(s)")
        return paths


statistics_service = StatisticsService()
