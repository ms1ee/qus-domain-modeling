"""System-wide statistics and chart generation based on database query results."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatisticsService:
    """Read-only statistics for administrators."""

    @staticmethod
    def _scalar(sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_summary(self):
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"
                ),
            }
        except DatabaseError:
            return None

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookName AS book_name, BookId AS book_id, NumCanBorrow AS current_stock "
                "FROM book WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        sql = (
            "SELECT b.BookId AS book_id, b.BookName AS book_name, COUNT(ub.rowid) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        sql = (
            "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS cnt "
            "FROM book GROUP BY 1 ORDER BY cnt DESC"
        )
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate a bar chart (circulation) and a pie chart (categories). Returns saved paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["times"] > 0][:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["book_name"][:18] for row in frequency],
                [row["times"] for row in frequency],
                "Top Circulated Books",
                "circulation_frequency",
            )
            if path:
                paths.append(path)
        distribution = self.get_category_distribution()
        if distribution:
            path = chart_generator.generate_pie_chart(
                [row["category"] for row in distribution],
                [row["cnt"] for row in distribution],
                "Book Distribution by Category",
                "category_distribution",
            )
            if path:
                paths.append(path)
        return paths


statistics_service = StatisticsService()
