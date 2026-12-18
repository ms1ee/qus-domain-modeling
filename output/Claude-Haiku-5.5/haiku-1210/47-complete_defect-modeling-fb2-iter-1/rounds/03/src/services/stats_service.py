"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    def _scalar(self, sql):
        try:
            rows = db_manager.execute_query(sql)
            return int(rows[0]["c"]) if rows else 0
        except DatabaseError:
            return 0

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
        }

    def get_low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookName AS book_name, BookId AS book_id, NumStorage AS stock FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        try:
            return db_manager.execute_query(
                "SELECT b.BookId AS book_id, b.BookName AS book_name, "
                "(SELECT COUNT(*) FROM user_book ub WHERE ub.BookId = b.BookId AND ub.BookingState = 0) AS times "
                "FROM book b ORDER BY times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS c "
                "FROM book GROUP BY category ORDER BY c DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create a bar chart (circulation) and a pie chart (categories). Returns saved paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["times"] > 0][:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["book_name"] for row in frequency],
                [row["times"] for row in frequency],
                "Top circulated books",
                "circulation_bar",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["category"] for row in categories],
                [row["c"] for row in categories],
                "Book distribution by category",
                "category_pie",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
